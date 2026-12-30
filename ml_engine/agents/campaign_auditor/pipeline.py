"""Offline, source-specific history audits and held-out synthetic evaluation."""

import random
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from sklearn.metrics import pairwise_distances_argmin
from threadpoolctl import threadpool_limits

from ml_engine.agents.influencer_intel.features import fit_caption_encoder
from ml_engine.agents.influencer_intel.pipeline import _load_topics
from ml_engine.data.ingest import Dataset
from ml_engine.data.splits import Split, SplitGuard

from .alignment import content_vector, normalize
from .benchmark import Benchmark, donor_topics
from .detectors import DAY, Post
from .schemas import Evaluation, Profile, Snapshot


def histories(rows, topics):
    vectors = topics.embed(rows)
    labels = pairwise_distances_argmin(vectors, topics.centroids)
    grouped = defaultdict(list)
    for row, label, vector in zip(rows, labels, vectors, strict=True):
        grouped[row.record.creator_id].append(Post(row.record, int(label), vector))
    return {key: tuple(posts) for key, posts in grouped.items()}


def cohorts(training, seed):
    # Split by identity, without inspecting the future for cohort assignment.
    keys = sorted(
        k for k, h in training.items() if len(h) >= 15 and h[-1].time - h[0].time >= 42 * DAY
    )
    if len(keys) < 10:
        raise ValueError("Need at least ten creators with 15 TRAIN posts over six weeks")
    random.Random(seed).shuffle(keys)
    a, b = len(keys) * 4 // 10, len(keys) * 7 // 10
    reference = {k: training[k] for k in keys[:a]}
    calibration = {k: training[k] for k in keys[a:b]}
    return reference, calibration, keys[b:]


def run(dataset: Dataset, root: Path, seed: int = 42, *, capture=None) -> Snapshot:
    if capture is not None and dataset.report.data_source_type != "DEMO_SEED":
        raise ValueError("Replay export requires synthetic data")
    if not dataset.rows or not dataset.report.valid or not dataset.dataset_id:
        raise ValueError("A validated CSV is required")
    with threadpool_limits(limits=1):
        return _build(dataset, root, seed, capture)


def _build(dataset, root, seed, capture=None):
    train = tuple(row for row in dataset.rows if row.split == Split.TRAIN)
    SplitGuard.training_rows(train)
    topics = _load_topics(root, dataset, train)
    original = histories(train, topics)
    reference, calibration, test_ids = cohorts(original, seed)
    selected = set(reference) | set(calibration)
    fit_rows = tuple(r for r in train if r.record.creator_id in selected)
    benchmark = Benchmark.fit(reference, calibration, fit_rows, seed)
    # Reuse the guarded Agent 2 TF-IDF vocabulary. The API needs only term weights.
    tf = fit_caption_encoder(train).steps[0][1]
    idf = dict(zip(tf.get_feature_names_out(), tf.idf_, strict=True))

    later = tuple(r for r in dataset.rows if r.split != Split.TRAIN)
    if not later:
        raise ValueError("No held-out observations")
    for key, tail in histories(later, topics).items():
        original[key] = original.get(key, ()) + tail
    active = {r.record.creator_id for r in later if r.split == Split.FINAL_TEST}
    held_out = [original[k] for k in test_ids if k in active]
    if not held_out:
        raise ValueError("No held-out creator has a FINAL_TEST observation")
    overall, by_type = benchmark.compare(
        held_out, donor_topics(reference.values()), seed + 1, capture=capture
    )
    source = dataset.report.data_source_type
    evaluation = Evaluation(
        dataset_id=dataset.dataset_id,
        data_source_type=source,
        as_of=dataset.rows[0].t_end,
        seed=seed,
        embedding=topics.embedding,
        reference_creators=len(reference),
        calibration_creators=len(calibration),
        held_out_creators=len(held_out),
        baseline_threshold=benchmark.baseline_threshold,
        auditor_threshold=benchmark.auditor_threshold,
        overall=overall,
        per_alteration=by_type,
    )
    # Publish actual histories only. None of the in-memory challenge copies reach the API.
    signals = benchmark.detectors.signals(list(original.values()))
    risks = benchmark.calibration.predict(signals)
    profiles = {}
    for (key, history), signal, risk in zip(original.items(), signals, risks, strict=True):
        captions = [normalize(post.record.caption) for post in history]
        profiles[key] = Profile(
            integrity=signal.explain(risk), vector=content_vector(captions, idf), captions=captions
        )
    snapshot = Snapshot(evaluation=evaluation, idf=idf, profiles=profiles)
    directory = root / "artifacts" / "campaign_auditor"
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as folder:
        path = Path(folder) / f"{source}.json"
        path.write_text(snapshot.model_dump_json(), encoding="utf-8")
        path.replace(directory / path.name)
    from ml_engine.agents.publications import record

    count = sum(p.integrity.trust_status == "HIGH_RISK" for p in profiles.values())
    record(
        directory / path.name, snapshot, f"{count} of {len(profiles)} profiles at high Trust Risk"
    )
    return snapshot

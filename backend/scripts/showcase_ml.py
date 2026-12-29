"""Inference on fictional creator histories using the frozen DEMO_SEED publications."""

from collections import Counter
from datetime import timedelta
from pathlib import Path
from random import Random

import joblib
from threadpoolctl import threadpool_limits

from ml_engine.agents.campaign_auditor.alignment import content_vector, normalize
from ml_engine.agents.campaign_auditor.pipeline import Benchmark, cohorts, histories
from ml_engine.agents.campaign_auditor.schemas import Profile
from ml_engine.agents.campaign_auditor.schemas import Snapshot as Audits
from ml_engine.agents.influencer_intel.features import FeatureBuilder
from ml_engine.agents.influencer_intel.pipeline import _load_topics
from ml_engine.agents.trend_scout.schemas import Snapshot
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Record, Split, SplitRow
from ml_engine.planner.catalog import Catalog

ROOT = Path(__file__).resolve().parents[2]
PEOPLE = [
    (
        "Mira Plays",
        "Gaming and technology",
        87000,
        "gaming headset microphone game streaming esports mobile",
    ),
    ("Ravi Reboots", "Tech", 7800, "laptop reviews budget pc benchmarks"),
    ("Tara Renders", "Productivity", 22000, "mechanical keyboards productivity desk setup"),
    ("Kabir Arena", "Gaming", 410000, "game streaming esports mobile"),
    ("Leela Lifts", "Fitness", 64000, "smart watches fitness VR health"),
    ("Adi Builds", "Tech", 1200000, "laptop reviews gaming graphics"),
    ("Naina Studio", "Lifestyle", 31000, "plant care lifestyle studio lighting"),
    ("Om Controls", "Gaming", 8400, "controller mods gaming headset reviews"),
    ("Isha Active", "Fitness", 340000, "fitness VR gaming workouts"),
    ("Yash Focus", "Productivity", 120000, "desk setup mechanical keyboards"),
    ("Zoya Tech", "Tech", 1500000, "smart watches laptop reviews"),
    ("Dev on Air", "Gaming", 45000, "game streaming esports mobile microphone"),
]
CITIES = ["Bengaluru", "Mumbai", "Delhi", "Pune", "Hyderabad"]


def outcome(i, j, uid, now):
    name, _, n, theme = PEOPLE[i]
    views = int(
        n
        * (0.36 if n < 100000 else 0.14)
        * [1.22, 0.81, 0.56][j]
        * Random(127 + i + j).uniform(0.91, 1.09)
    )
    return Record(
        str(uid),
        name,
        now - timedelta(days=23 - j * 7, hours=12 - i),
        theme + " #CreatorDesk #StudioTour",
        views,
        n,
        "DEMO_SEED",
    )


def history(i, uid, now):
    name, _, followers, theme = PEOPLE[i]
    rng = Random(812 + i)
    for j in range(60):
        if i == 10 and 18 <= j < 39:
            continue
        topic = "plant care indoor gardening soil watering" if i == 10 and j >= 55 else theme
        caption = f"{topic} · {['setup', 'tutorial', 'comparison', 'tips'][j % 4]} {j + 1}"
        views = round(
            followers
            * (0.36 if followers < 100000 else 0.14)
            * rng.uniform(0.82, 1.16)
            * (1 + j / 300)
        )
        if i == 3 and 53 <= j < 55:
            views *= 5
        yield Record(
            str(uid),
            name,
            now - timedelta(days=32 + 7 * (59 - j), minutes=i),
            caption,
            views,
            followers,
            "DEMO_SEED",
        )


def report(model, folder):
    return model.model_validate_json((ROOT / "artifacts" / folder / "DEMO_SEED.json").read_bytes())


@threadpool_limits.wrap(limits=1)
def score(ids, now):
    dataset = read_csv(ROOT / "data/synthetic/demo_seed.csv", demo=True)
    train = tuple(r for r in dataset.rows if r.split == Split.TRAIN)
    topics = _load_topics(ROOT, dataset, train)
    scout = report(Snapshot, "trend_scout")
    audits = report(Audits, "campaign_auditor")
    weights = report(Catalog, "planner").validation
    bundle = joblib.load(
        ROOT / "models" / "influencer_intel" / "DEMO_SEED" / f"{dataset.dataset_id[:24]}.joblib"
    )
    if bundle.dataset_id != dataset.dataset_id or any(
        m.data_source_type != "DEMO_SEED" or m.dataset_id != dataset.dataset_id
        for m in (scout.metadata, audits.evaluation, weights)
    ):
        raise ValueError("Rebuild matching DEMO_SEED artifacts before seeding")
    print("Computing frozen topics, CQR predictions and calibrated history signals", flush=True)
    # Use the frozen benchmark calendar. Only relative intervals enter the history model.
    end = train[0].t_end
    rows = tuple(
        SplitRow(p, end)
        for p in sorted(
            (p for i, key in enumerate(ids) for p in history(i, key, end)),
            key=lambda p: p.published_at,
        )
    )
    builder = FeatureBuilder(topics, bundle.encoder)
    builder.build(rows)
    prior = bundle.forecast(builder.next_posts())
    # Evaluate the past campaign before advancing to this week's passport and new plan.
    slots = sorted(
        (outcome(i, j, uid, end) for i, uid in enumerate(ids) for j in range(3)),
        key=lambda p: p.published_at,
    )
    builder.build(tuple(SplitRow(p, end) for p in slots))
    forecasts = bundle.forecast(builder.next_posts())
    reference, calibration, _ = cohorts(histories(train, topics), 42)
    selected = set(reference) | set(calibration)
    benchmark = Benchmark.fit(
        reference, calibration, tuple(r for r in train if r.record.creator_id in selected), 42
    )
    groups = histories(rows, topics)
    signals = benchmark.detectors.signals(list(groups.values()))
    risks = benchmark.calibration.predict(signals)
    output = {}
    for (key, posts), signal, risk in zip(groups.items(), signals, risks, strict=True):
        captions = [normalize(p.record.caption) for p in posts]
        profile = Profile(
            integrity=signal.explain(risk),
            vector=content_vector(captions, audits.idf),
            captions=captions,
        )
        tid = Counter(p.topic for p in posts).most_common(1)[0][0]
        trend = next(t for t in scout.topics if t.topic_id == tid)
        output[key] = dict(
            profile=profile.model_dump(mode="json"),
            forecast=forecasts[key].model_dump(mode="json"),
            historical=prior[key].model_dump(mode="json"),
            topic=trend.label,
            growth=trend.growth_rate if trend.eligible else 0,
            weights=weights.winner.weights.model_dump(),
            dataset=dataset.dataset_id,
            as_of=now.isoformat(),
        )
        print(
            posts[0].record.creator_name,
            [f.code for f in profile.integrity.integrity_flags],
            round(float(risk), 2),
        )
    return output

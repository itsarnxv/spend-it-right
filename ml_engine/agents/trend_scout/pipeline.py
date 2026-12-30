"""Build one snapshot offline. No database or network serving code here."""

from bisect import bisect_left
from collections import Counter
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from ml_engine.data.ingest import Dataset
from ml_engine.data.splits import WINDOW, DataLeakageError, Split

from .evaluate import evaluate, origins, predict_at
from .forecaster import WEEK, eligible, fit_forecasters, growth, weekly_counts
from .schemas import Metadata, RelatedCreator, Snapshot, TopicDetail
from .topics import freeze_topics


def _details(i, label, times, history_start, origin, model, creators, names):
    history = weekly_counts(times, origin, (origin - history_start) // WEEK)
    prediction = model.predict(history, origin)
    previous = sum(history[-4:])
    return TopicDetail(
        topic_id=i,
        label=label,
        eligible=eligible(history),
        history=history,
        forecast=prediction.forecast,
        lower=prediction.lower,
        upper=prediction.upper,
        growth_delta=prediction.total - previous,
        growth_rate=growth(prediction.total, previous),
        related_creators=[
            RelatedCreator(creator_id=key, creator_name=names[key], posts=n)
            for key, n in creators.most_common(10)
        ],
        related_brands=[],
        brand_data_available=False,
    )


def run(
    dataset: Dataset,
    root: Path,
    *,
    tfidf=False,
    window=Split.FINAL_TEST,
    dates=None,
    prophet=False,
    capture=None,
) -> Snapshot:
    if capture is not None and dataset.report.data_source_type != "DEMO_SEED":
        raise ValueError("Replay export requires synthetic data")
    if not dataset.report.valid or not dataset.rows or not dataset.dataset_id:
        raise ValueError("A validated competition or demo dataset is required")
    # Suppress oversubscription on CI and machines with many BLAS/OpenMP threads.
    with threadpool_limits(limits=1):
        return _build(dataset, root, tfidf, window, dates, prophet, capture)


def _build(dataset, root, tfidf, window, dates, prophet, capture=None):
    rows = dataset.rows  # read_csv sorts by UTC publication time
    source = dataset.report.data_source_type
    end = rows[0].t_end
    cutoff = end - 2 * WINDOW
    schedule = origins(end, window, dates)
    model_dir = root / "models"
    if source == "BENCHMARK_CSV":
        model_dir = model_dir / source / dataset.dataset_id
    train = rows[: bisect_left(rows, cutoff, key=lambda r: r.published_at)]
    if train and train[0].record.data_source_type != source:
        raise DataLeakageError("Unexpected source in TRAIN")
    topics = freeze_topics(train, model_dir / "trend_scout_topics.joblib", tfidf=tfidf)
    models = fit_forecasters(train, topics, prophet=prophet)
    provenance = dict(
        data_source_type=source,
        dataset_id=dataset.dataset_id,
        embedding=topics.embedding,
        train_until=cutoff,
        train_count=topics.train_count,
        topic_count=len(topics.labels),
    )
    times = [[] for _ in topics.labels]
    creators = [Counter() for _ in topics.labels]
    names = {}
    cursor = 0

    def observe_before(origin):
        nonlocal cursor
        stop = bisect_left(rows, origin, lo=cursor, key=lambda r: r.published_at)
        batch = rows[cursor:stop]
        for row, i in zip(batch, topics.transform(batch), strict=True):
            times[i].append(row.published_at)
            creators[i][row.record.creator_id] += 1
            names[row.record.creator_id] = row.record.creator_name
        cursor = stop

    start = train[0].published_at
    predictions = {}
    for origin in schedule:
        observe_before(origin)
        predictions[origin] = predict_at(times, start, models, origin)
    # The tuning run never consumes FINAL_TEST. For the latest demo forecast include T_end.
    latest = end - WINDOW if window == Split.TUNING else end + timedelta(microseconds=1)
    observe_before(latest)
    report = evaluate(times, predictions, window, provenance)
    if capture is not None:
        capture(times, predictions)
    details = [
        _details(i, label, times[i], start, latest, models[i]["ARIMA"], creators[i], names)
        for i, label in enumerate(topics.labels)
    ]
    details.sort(key=lambda t: (-t.growth_rate, -t.growth_delta, t.topic_id))
    snapshot = Snapshot(
        metadata=Metadata(**provenance, origin=latest, model="ARIMA(1,0,0)"),
        evaluation=report,
        topics=details,
    )
    directory = root / "artifacts" / "trend_scout"
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as folder:
        temp = Path(folder) / f"{source}.json"
        temp.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(directory / temp.name)
    from ml_engine.agents.publications import record

    top = next((t for t in snapshot.topics if t.eligible), None)
    summary = (
        f"{top.label} · {sum(top.forecast):.1f} forecast posts" if top else "No eligible topics"
    )
    record(directory / temp.name, snapshot, summary)
    return snapshot

"""Run the two prediction contexts from a validated CSV and matching frozen topics."""

import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
from threadpoolctl import threadpool_limits

from ml_engine.agents.trend_scout.topics import FrozenTopics
from ml_engine.data.ingest import Dataset
from ml_engine.data.splits import WINDOW, DataLeakageError, Split

from .evaluate import evaluate
from .features import FeatureBuilder, fit_caption_encoder
from .model import QuantileModel, consistency
from .schemas import Calibration, Evaluation, Forecast, Snapshot


@dataclass(frozen=True)
class Bundle:
    dataset_id: str
    encoder: object
    history_only: QuantileModel
    with_draft: QuantileModel

    def forecast(self, frame):
        predictions = self.history_only.predict(frame)
        drivers = self.history_only.drivers(frame)
        result = {}
        for key, row, (lo, center, hi), why in zip(
            frame.index, frame.itertuples(), predictions, drivers, strict=True
        ):
            ratio = (hi - lo) / max(center, 1)
            result[key] = Forecast(
                creator_id=key,
                usual_result=row.usual_result,
                pred_low=lo,
                pred_median=center,
                pred_high=hi,
                drivers=why,
                width_ratio=ratio,
                growth_slope_4w=row.growth_slope_4w,
                consistency=consistency(ratio, row.growth_slope_4w),
            )
        return result


def _load_topics(root, dataset, train) -> FrozenTopics:
    # Trusted local outputs of Prompt 03 only. No pickle uploads or API deserialization.
    source = dataset.report.data_source_type
    directory = root / "models"
    if source == "BENCHMARK_CSV":
        directory = directory / source / dataset.dataset_id
    report = root / "artifacts" / "trend_scout" / f"{source}.json"
    metadata = json.loads(report.read_bytes())["metadata"]
    if metadata["dataset_id"] != dataset.dataset_id or metadata["data_source_type"] != source:
        raise DataLeakageError("Run Trend Scout for this exact dataset first")
    topics = joblib.load(directory / "trend_scout_topics.joblib")
    if (
        not isinstance(topics, FrozenTopics)
        or topics.source != source
        or topics.train_count != len(train)
        or topics.train_until != train[0].t_end - 2 * WINDOW
        or topics.embedding != metadata["embedding"]
    ):
        raise DataLeakageError("Incompatible frozen topic mapper")
    return topics


def run(dataset: Dataset, root: Path, *, metric="performance", capture=None) -> Snapshot:
    if capture is not None and dataset.report.data_source_type != "DEMO_SEED":
        raise ValueError("Replay export requires synthetic data")
    if not dataset.report.valid or not dataset.dataset_id or not dataset.rows:
        raise ValueError("A validated dataset is required")
    with threadpool_limits(limits=1):
        return _build(dataset, root, metric, capture)


def _build(dataset, root, metric, capture=None):
    source = dataset.report.data_source_type
    rows = {split: tuple(r for r in dataset.rows if r.split == split) for split in Split}
    if not all(rows.values()):
        raise ValueError("Training, calibration and test splits must all have observations")
    topics = _load_topics(root, dataset, rows[Split.TRAIN])
    encoder = fit_caption_encoder(rows[Split.TRAIN])
    builder = FeatureBuilder(topics, encoder)
    train = builder.build(rows[Split.TRAIN])
    history = QuantileModel.fit(train, with_draft=False)
    draft = QuantileModel.fit(train, with_draft=True)
    tuning = builder.build(rows[Split.TUNING])
    bundle = Bundle(dataset.dataset_id, encoder, history.calibrate(tuning), draft.calibrate(tuning))

    models = root / "models" / "influencer_intel" / source
    models.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=models) as directory:
        # Keep paths short in Windows temp directories. Bundle stores the full ID.
        path = Path(directory) / f"{dataset.dataset_id[:24]}.joblib"
        joblib.dump(bundle, path, compress=3)
        saved = joblib.load(path)
        # Evaluate and serve only predictions from the reloaded, calibrated models.
        builder.encoder = saved.encoder
        test = builder.build(rows[Split.FINAL_TEST])

        def report(model):
            return Calibration(
                q_hat=model.q_hat,
                tuning=evaluate(model, tuning, Split.TUNING),
                final_test=evaluate(model, test, Split.FINAL_TEST),
            )

        evaluation = Evaluation(
            data_source_type=source,
            dataset_id=dataset.dataset_id,
            as_of=dataset.rows[0].t_end,
            metric=metric,
            train_count=len(train.rows),
            topic_embedding=topics.embedding,
            history_only=report(saved.history_only),
            with_draft=report(saved.with_draft),
        )
        snapshot = Snapshot(evaluation=evaluation, forecasts=saved.forecast(builder.next_posts()))
        if capture is not None:
            capture(saved, tuning, test)
        path.replace(models / path.name)

    reports = root / "artifacts" / "influencer_intel"
    reports.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=reports) as directory:
        path = Path(directory) / f"{source}.json"
        path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
        path.replace(reports / path.name)
    from ml_engine.agents.publications import record

    forecasts = snapshot.forecasts.values()
    total = sum(f.pred_median for f in forecasts)
    record(
        reports / path.name,
        snapshot,
        f"{len(forecasts)} forecasts · sum of medians {total:,.0f} {metric}",
    )
    return snapshot

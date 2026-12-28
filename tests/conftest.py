from datetime import date, timedelta

import pytest


@pytest.fixture(scope="session")
def competition_format_csv() -> bytes:
    """Boundary fixture for the CSV contract. Never used as competition evidence."""
    end = date(2025, 1, 1)
    ages = (366, *range(10, 351, 10), 112, 113, 56, 0)
    lines = ["creator_id,creator_name,date,caption,performance,followers"]
    for creator in range(300):
        for age in ages:
            day = end - timedelta(days=age)
            lines.append(f"c{creator},Fixture {creator},{day},item {age},0,10")
    return ("\n".join(lines) + "\n").encode()


@pytest.fixture(scope="session")
def trend_run(tmp_path_factory):
    from ml_engine.agents.trend_scout.pipeline import run
    from ml_engine.agents.trend_scout.topics import FrozenTopics
    from ml_engine.data.ingest import read_csv
    from ml_engine.data.splits import Split
    from ml_engine.data.synthetic_benchmark import generate_csv

    dataset = read_csv(generate_csv(), demo=True)
    root = tmp_path_factory.mktemp("trend_scout")
    artifact = root / "models" / "trend_scout_topics.joblib"
    original = FrozenTopics.transform
    seen = set()
    frozen = None

    def observe(mapper, rows):
        nonlocal frozen
        seen.update(row.split for row in rows)
        if frozen is None:
            frozen = artifact.read_bytes()
        assert artifact.read_bytes() == frozen
        return original(mapper, rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(FrozenTopics, "transform", observe)
        snapshot = run(dataset, root, tfidf=True)
    assert seen == set(Split)
    assert artifact.read_bytes() == frozen
    return root, dataset, snapshot


@pytest.fixture(scope="session")
def intel_run(trend_run):
    from ml_engine.agents.influencer_intel.pipeline import run

    root, dataset, _ = trend_run
    return root, dataset, run(dataset, root)


@pytest.fixture(scope="session")
def auditor_run(trend_run):
    from ml_engine.agents.campaign_auditor.pipeline import run

    root, dataset, _ = trend_run
    return root, dataset, run(dataset, root)


@pytest.fixture(scope="session")
def planner_run(intel_run, auditor_run):
    from ml_engine.planner.tune_weights import run

    root, dataset, _ = intel_run
    return root, dataset, run(dataset, root)

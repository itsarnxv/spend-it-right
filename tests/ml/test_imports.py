from importlib import import_module

import pytest


@pytest.mark.parametrize(
    "name",
    [
        "ml_engine",
        "ml_engine.trend_scout",
        "ml_engine.influencer_intel",
        "ml_engine.campaign_auditor",
        "ml_engine.spending_planner",
        "ml_engine.counterfactual_engine",
        "ml_engine.benchmarks",
    ],
)
def test_module_imports(name: str) -> None:
    assert import_module(name).__name__ == name

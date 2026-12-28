"""Validate a published, isolated DEMO_SEED run. No writes, live credentials or network."""

import argparse
from pathlib import Path

from backend.app.services import planner
from ml_engine.planner.explainer import Optimize


def check(condition, description):
    if not condition:
        raise RuntimeError(description)


def audit(root: Path):
    planner.REPORTS = root / "artifacts"
    source = "DEMO_SEED"
    t = planner.read(planner.Trends, "trend_scout", source).evaluation
    i = planner.read(planner.Intel, "influencer_intel", source).evaluation
    a = planner.read(planner.Audit, "campaign_auditor", source).evaluation
    p = planner.read(planner.Catalog, "planner", source).validation
    check(
        all(x.data_source_type == source and x.dataset_id == p.dataset_id for x in [t, i, a, p]),
        "Mismatched demo snapshots",
    )
    print("DEMO_SEED dataset", p.dataset_id, "topics", t.topic_count, "TRAIN", t.train_count)
    check(
        t.window == "FINAL_TEST"
        and len({d.origin for d in t.dates}) == 5
        and t.random_seeds == 100,
        "Trend evaluation window",
    )
    baselines = ("LastMonthFastestGrowersBaseline", "RandomChoiceBaseline")
    check(
        any(
            all(t.averages[m].precision_at_10 > t.averages[b].precision_at_10 for b in baselines)
            for m in ("ARIMA", "ETS")
        ),
        "Trend precision did not beat both baselines",
    )
    for d in t.dates:
        model = d.scores["ARIMA"]
        for name in baselines:
            baseline = d.scores[name]
            check(
                model.precision_at_10 > baseline.precision_at_10
                and model.recall_at_10 > baseline.recall_at_10
                and model.ndcg_at_10 > baseline.ndcg_at_10
                and model.mae < baseline.mae
                and model.mape_percent is not None
                and baseline.mape_percent is not None
                and model.mape_percent < baseline.mape_percent,
                f"ARIMA comparison failed at {d.origin} vs {name}",
            )
    for key in ("ARIMA", "ETS", *baselines):
        print(key, t.averages[key].model_dump_json())
    for context in ("history_only", "with_draft"):
        for split in ("tuning", "final_test"):
            score = getattr(getattr(i, context), split)
            check(0.75 < score.coverage < 0.85, f"Coverage failed for {context} {split}")
            print(context, split, score.coverage, score.pinball_loss)
            for name, group in score.per_tier.items():
                if not 0.75 < group.coverage < 0.85:
                    print("WARNING subgroup outside band", name, group.coverage)
    check(
        set(a.per_alteration) == {"SPIKE_5X_2WK", "DELETE_ONE_THIRD", "TOPIC_SWAP_LAST_5"},
        "Missing alteration",
    )
    for label, pair in {"overall": a.overall, **a.per_alteration}.items():
        agent = pair.campaign_auditor
        base = pair.largest_jump_baseline
        print(label, "F1", agent.f1, base.f1, "AUC", agent.roc_auc, base.roc_auc)
        if agent.recall < base.recall:
            print("WARNING lower recall", label, agent.recall, base.recall)
    check(
        a.overall.campaign_auditor.f1 > a.overall.largest_jump_baseline.f1
        and a.overall.campaign_auditor.roc_auc > a.overall.largest_jump_baseline.roc_auc,
        "Mixed audit baseline",
    )
    check(p.split == "TUNING" and len(p.trials) == 27, "Planner validation")
    print("TUNING", p.winner.model_dump_json())
    for budget in (1000000, 600000, 200000):
        request = Optimize(
            budget=budget, brief=dict(target_topics=["gaming headset"], target_audience="gamers")
        )
        plan = planner.recommend(request, source).recommendation
        rows = plan.allocations
        check(plan.total_spend + plan.unspent_reserve == budget, "Unreconciled reserve")
        check(
            plan.sensitivity
            and plan.risks
            and len(plan.rejected_alternatives) == 5
            and all(x.reason for x in plan.rejected_alternatives)
            and all(
                x.reasons and 0 <= x.low_estimate <= x.median_estimate <= x.high_estimate
                for x in rows
            ),
            "Incomplete allocation evidence or invalid range",
        )
        check(len(rows) == len({x.creator_id for x in rows}), "Duplicate allocation")
        check(len({x.creator_id for x in rows}) >= 4, "Minimum creators")
        check(sum(x.followers >= 1000000 for x in rows) <= 2, "Mega cap")
        check(
            all(
                1 <= x.posts <= 3 and x.allocation == x.posts * x.price_per_post <= 350000
                for x in rows
            ),
            "Post and creator caps",
        )
        check(sum(x.allocation for x in rows) == plan.total_spend <= budget, "Budget cap")
        check(
            all(x.trust_risk_score < 0.7 and "AVOID_LIST_CONFLICT" not in x.flags for x in rows),
            "Critical exclusions",
        )
        print(
            "INR",
            budget,
            "selected",
            len(rows),
            "allocated",
            plan.total_spend,
            "reserve",
            plan.unspent_reserve,
        )
    print("All demo gates passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    audit(parser.parse_args().root)

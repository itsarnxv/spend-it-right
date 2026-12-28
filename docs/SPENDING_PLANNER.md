# Spending Planner

## Local setup

Use the activated project environment and run from the repository root.
First generate the [Trend Scout](TREND_SCOUT.md), [Influencer Intel](INFLUENCER_INTEL.md)
and [Campaign Auditor](CAMPAIGN_AUDITOR.md) reports for the same CSV. Trend
Scout must include the latest data. Its tuning-only snapshot ends too early.

```powershell
python -m pip install -r backend/requirements-dev.txt
python -m ml_engine.planner.tune_weights data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
docker compose exec backend alembic -c backend/alembic.ini upgrade head
```

Omit `--demo` for a competition file. Use the same `--root` as the other
agents for an alternate workspace. The standard API reads only the default
workspace through read-only mounts. Rebuild reports and the planner catalog
whenever the input changes.

## Review a plan

Open [Swagger](http://127.0.0.1:8000/docs) and use an access token from
the [authentication flow](../backend/README.md). A brand, agency or admin
can review demo data. Only admins may use `?source=BENCHMARK_CSV`.
OAuth histories are excluded. Send the following JSON to
`POST /api/v1/planner/optimize`.

```json
{
  "brief": {
    "target_topics": ["gaming", "speedrunning"],
    "target_audience": "gaming",
    "things_to_avoid": []
  },
  "objective": "MAXIMIZE_PERFORMANCE",
  "pricing_mode": "COMPETITION_RATE_CARD",
  "budget": 1000000,
  "decay": [1, 0.85, 0.70]
}
```

- Change `budget` to 600000 and submit again for a new immutable proposal.
  The previous proposal and any approval retain their original values.
  An optional `creator_ids` list restricts eligibility to a specific pool.
- Use `POST /api/v1/planner/simulate` with the same fields, replacing
  `budget` with `"budgets": [1000000, 600000, 200000]`. Two or three
  distinct budgets return independent recommendations or infeasibility
  details. No proposal or approval is saved for simulations.
- Review the proposed allocation, uncertainty, flags, reserve, five highest
  unselected medians and the ±20% sensitivity scenarios. Use
  `GET /api/v1/planner/plans/{plan_id}` to retrieve the saved decision.
- Only after a person reviews and accepts the exact proposal should the
  owner send `{"confirm": true}` to
  `POST /api/v1/planner/plans/{plan_id}/approve`. The authenticated user ID,
  database timestamp and identical decision snapshot form an immutable
  approval. It creates an audit event. A second approval returns 409.
  The API derives ACTIVE exclusively from the approval row. No payment,
  reservation, contracting or dispatch integration exists.

## Pricing and feasibility

| Followers | Competition INR per post |
| --- | ---: |
| Below 10,000 | 5,000 |
| 10,000–49,999 | 12,000 |
| 50,000–249,999 | 40,000 |
| 250,000–999,999 | 1,20,000 |
| 1,000,000 or more | 3,00,000 |

For `MARKETPLACE_CUSTOM`, provision creator-configured rate cards in the
trusted, ignored file `artifacts/planner/<source>.rates.json`. Its fields
are `dataset_id`, `data_source_type` and `custom_rates`. Use the exact ID
and source from the planner catalog. The last field maps each external
creator ID to their configured rate dictionary keyed by deliverable.
Specify `rate_key` in the request, defaulting to `post`. Accepted prices are
positive whole INR. A missing file returns 503. Creators missing the requested
price are excluded. Clients cannot submit rate overrides to the planning API.
Offline identifiers have no verified mapping to account profiles. No private
marketplace rates ship with the demo.

Hard exclusions cover avoid-list conflicts, critical history risk (HIGH_RISK
or score at least 0.70), and first posts that exceed INR 350,000.
Critical blocks cannot be bypassed through plan approval. Compare zero,
one or two mega creators and fill the other places with the least costly
eligible non-mega creators. The cheapest four first posts give the exact
minimum. A 422 `InfeasibleBudgetError` reports the minimum and shortfall.
A null minimum means no larger budget can fix the candidate pool.

## Optimization and interpretation

For every feasible creator CP-SAT binds selection to their first post,
requires posts in order, limits them to three, and enforces the budget,
individual cap, four distinct creators and at most two mega creators.
Costs are integer INR throughout. Objective coefficients are rounded at
up to six fractional digits with overflow protection. The service returns
503 if the solver cannot prove optimality within its search limit.

The first-post value starts from the predicted median. For `BRIEF_ALIGNED`
it starts from the median times the auditor's fit score. Both objectives
deduct lambda times half of the prediction interval width and mu times
history risk. They add gamma times the four-week growth rate for the
creator's most frequent frozen topic. An ineligible topic contributes zero.
Each consecutive post scales value and estimates by its fatigue factor.
The default performance objective still enforces every avoid-list conflict.
A soft mismatch appears in the evidence. Choose `BRIEF_ALIGNED` when
relative fit should also change the ranking.

The response includes expected low, median and high scenarios summed across
allocations, alongside separate adjusted utility. Aggregation assumes the
same decay curve for all creators. Individual 80% intervals do not establish
80% joint campaign coverage. The model does not measure unique reach or
audience overlap.

## Weight selection

The offline job uses the frozen TRAIN topic mapper, TRAIN-only ARIMA and
CatBoost coefficients, and TRAIN-only integrity detectors. It recalibrates
the historical forecast using only the first 14 TUNING days. At that
origin it reconstructs each creator's follower count, dominant topic,
growth, predicted range and trust risk. No end-of-dataset predictions
supply historical signals.

The remaining 42 TUNING days supply the first three observed outcomes per
creator. Unpublished slots deliver zero. For each of 27 weight triples,
solve the same three competition budgets and score each selected slot's
observed outcome with fatigue. The proxy return is this realized performance
divided by INR spent. There is no revenue or actual ad-spend evidence.
Relative regret is the gap to a second feasible solve using hindsight slot
outcomes, divided by that hindsight value with a floor of one. Choose
minimum average relative regret and break ties by higher average return.

The grid uses lambda in {0, 0.25, 0.5}, mu in {0, 0.5, 1} and gamma in
{0, 0.25, 0.5}. Scale mu and gamma by the median first-post forecast at
the replay origin. The demo validation record is `models/planner_weights.json`.
Competition weights are under `models/BENCHMARK_CSV/<dataset_id>/`.
Only after selection does the job publish current metadata and the validated
record to `artifacts/planner/<source>.json`. The API verifies the matching
source, dataset, timestamps and embedding across agents. Validation uses
one historical origin and competition rates. It cannot establish prospective
accuracy or commercial profitability.

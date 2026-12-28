# Influencer Intel

Run from the repository root with the project virtual environment active.
The job requires [Trend Scout](TREND_SCOUT.md) outputs for the same validated
dataset and source. Install the pinned CPU dependencies, then generate the
demo if starting with a fresh checkout.

```powershell
python -m pip install -r backend/requirements-dev.txt
python -m ml_engine.data.synthetic_benchmark
python -m ml_engine.agents.trend_scout data/synthetic/demo_seed.csv --demo --tfidf
python -m ml_engine.agents.influencer_intel data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

When matching Trend Scout artifacts already exist, skip the first agent's
run. For a MiniLM mapper also install `ml_engine/requirements-transformers.txt`.
Use the same `--root` for both jobs if keeping experiments in separate
directories. Only the default root publishes to the standard Compose mount.

For a competition run, use the official CSV path and omit `--demo` on both
commands. Only supply `--metric views` or `--metric likes` when the source
confirms that unit. The generic demo field is called `performance`.
Forecasts and error metrics are in the input units. The model never
infers private spending, impressions or identities from these counts.

## Inputs available at prediction time

- The history-only model predicts the next post after a creator's latest
  observation. It requires no future date, caption, topic or follower count.
  The API serves this model as of the end of the input snapshot.
- The draft model additionally uses the known candidate text, topic and
  scheduled UTC publication time. The offline evaluation uses these observed
  inputs to measure this separate scenario.
- Rows arrive chronologically. All posts at the same instant receive
  features before any of their outcomes enter history. Results from earlier
  holdout posts may inform subsequent predictions. This assumes earlier
  metrics are available by the next post. The CSV lacks measurement dates.
- Usual performance is the median of the last ten posts, or all available
  prior posts for a shorter history. A first post uses the median among
  earlier TRAIN rows in its observed follower tier, then the earlier global
  training median, then zero when no observations exist. The tier medians
  stop updating at the TRAIN boundary.
- History includes performance lags, rolling means, population standard
  deviation, IQR, the average performance-to-followers ratio over up to ten
  posts with nonzero denominators, posting frequency, last gap and slope.
  The ratio is an engagement proxy. The actual outcome may be views or likes.
- History windows end at the last known post. Scheduled features also count
  posts in the prior 30 days and measure growth in the 28 days strictly
  before the planned time. Growth is the regression slope of log(1 + result)
  per week, set to zero with fewer than three posts or no time variation.
- Draft features include lengths, hashtags, question and call-to-action flags,
  the frozen Trend Scout topic, its fraction of prior creator posts,
  TRAIN-only TF-IDF with up to eight SVD dimensions, weekday, cyclic hour
  and month. There is no holdout fit, scaling or early stopping.

## Calibration and evaluation

Each context trains three CatBoost regressors at quantiles 0.1, 0.5 and
0.9 on `log(1 + result) - log(1 + usual_result)`. Keep the median fixed and
bound the other predictions around it. On TUNING, rank the scores
`max(q10 - y, y - q90)` and take the 1-based order statistic at
`ceil(0.80 * (n + 1))`. Subtract that adjustment from the lower estimate
and add it to the upper estimate. Preserve ordering, then transform each
log ratio with `max(0, exp(y) * (usual_result + 1) - 1)`.

The JSON report includes empirical coverage, MAE, RMSE, each quantile's
pinball loss and mean width, overall and by observed follower tier.
NANO is below 10k, MICRO starts at 10k, MID at 100k, MACRO at 500k and
MEGA at 1M. Empty tiers are omitted. TUNING is the calibration sample.
FINAL_TEST is held out from fitting and calibration. Temporal changes can
move realized coverage away from 80%, especially within a tier. The CLI
saves the report and exits with failure if overall coverage in either
context or split falls outside the open interval (0.75, 0.85).

## Read-only API

| GET path under /api/v1 | Output |
| --- | --- |
| `/agents/influencer-intel/creators/{creator_id}/forecast` | Latest history-only forecast |
| `/creators/{creator_id}/forecast` | Same forecast through the shorter path |
| `/agents/influencer-intel/evaluation` | Calibration, overall and per-tier metrics |

Try [a demo creator](http://127.0.0.1:8000/api/v1/creators/DEMO_SEED:0001/forecast).
The five signed SHAP contributions explain the median log ratio relative
to the model baseline. They are associations in log units. The field
`usual_views` is populated only for a declared views dataset. Always
read `usual_result` together with `metric`.

Consistency follows an explicit heuristic. Width divided by
`max(pred_median, 1)` above 1 means VOLATILE. Otherwise a weekly log slope
above `log(1.05)` means GROWING. Remaining forecasts are CONSISTENT.
These labels are descriptive and do not assess fraud.

Send a bearer token for every request. The default is DEMO_SEED. Evaluations require a brand, agency or admin account. Add `?source=BENCHMARK_CSV` and an ADMIN bearer
token to access a competition report. Missing or incompatible reports
return 503 and unknown creators return 404. OAuth is excluded.

The offline job saves the six regressors, caption projection and calibration
in `models/influencer_intel/<source>/<first 24 dataset ID characters>.joblib`
and reloads them before scoring. The full ID is stored in the bundle.
Retain the matching frozen Trend Scout mapper for draft transforms.
Only load trusted local artifacts. FastAPI reads the atomically published
`artifacts/influencer_intel/<source>.json` and never unpickles models.
Rerun the jobs after replacing a source dataset.

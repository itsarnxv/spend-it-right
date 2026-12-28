# Trend Scout

Run from the project root in your activated Python environment. First install
the development dependencies as described in [project setup](../PROJECT_STATUS.md).
The container serves JSON. Training runs on the host.

## Build a demo snapshot

```powershell
python -m pip install -r ml_engine/requirements-transformers.txt
python -m ml_engine.data.synthetic_benchmark
python -m ml_engine.agents.trend_scout data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

The default downloads the pinned all-MiniLM-L6-v2 revision once. Captions
are embedded locally. Set `HF_HUB_OFFLINE=1` to use the populated cache.
For a small CPU-only installation use the development requirements and add
`--tfidf` instead of installing the transformer dependencies. To compare
without changing the served report, write to an alternate root.

```powershell
python -m ml_engine.agents.trend_scout data/synthetic/demo_seed.csv --demo --tfidf --root .cache/ci
```

For optional Prophet evaluation install `ml_engine/requirements-prophet.txt`
and include `--prophet`. It requires permission to execute the bundled Stan
binary. Interactive plotting is unused.

## Evaluate an official CSV

Use the validated [competition format](BENCHMARKS.md). This job reads the
CSV locally and has no database writes. Its normalized dataset ID can be
compared to the ID from admin ingestion. Omit `--demo` for competition data.
Use TUNING while choosing settings. Only run FINAL_TEST after fixing them.

```powershell
python -m ml_engine.agents.trend_scout data/official.csv --window TUNING
python -m ml_engine.agents.trend_scout data/official.csv --window FINAL_TEST
```

- The default window is FINAL_TEST. Each window starts with five scheduled
  origins at offsets 0, 7, 14, 21 and 28 days. To override, supply
  `--origins` followed by five distinct ISO timestamps with time zones. Each
  entire 28-day target must lie inside the selected window.
- Input validation computes the global end and split timestamps. Only TRAIN
  captions enter embedding fit, 60-cluster K-means and c-TF-IDF labeling.
  Inference uses frozen nearest centroids. The job fails if the training
  corpus cannot support the requested number of clusters.
- The demo mapper is `models/trend_scout_topics.joblib`. Official mappers
  use `models/BENCHMARK_CSV/<dataset_id>/trend_scout_topics.joblib`. Never
  deserialize a joblib file from an untrusted source.
- Each successful run publishes a single JSON file under
  `artifacts/trend_scout/<source>.json` containing metadata, topic details
  and the per-date and average evaluation report. Re-running replaces that
  source's latest output. Use `--root` to keep independent experiments.
  Generated outputs stay outside Git. The API only sees the JSON directory.

## Reading the forecasts

All times are UTC. History contains complete seven-day counts in ascending
order, including empty weeks. The last bin is [d − 7 days, d). Eligibility
requires 10 or more posts in [d − 56 days, d). All four target weeks
together cover [d, d + 28 days). A post at d is excluded from predictors.
Later dates may observe earlier weeks as they pass. Fitting always ends
before TUNING. A tuning run never assigns FINAL_TEST captions.

The published ARIMA(1,0,0) series was chosen before scoring. Its origin
is one microsecond after the final observation for FINAL_TEST runs or the
start of FINAL_TEST for tuning runs. This latest forecast has no scored
outcome in the report. Each lower and upper pair gives a nominal 80%
prediction interval for that week. The normal approximation uses fitted
innovation variance for ARIMA and damped Holt, and training residuals for
MA8 and Prophet. Values are clipped at zero. Coverage is uncalibrated.

Growth delta is the predicted four-week total minus the previous four-week
total. Growth rate divides the delta by the previous total with a one-post
denominator floor. Rank by rate, then delta, then ascending topic ID.

## Reading the evaluation

- Each model ranks the same eligible pool. Relevance means membership in
  the ten largest realized growth rates. At least ten eligible topics are
  required. Precision and recall coincide for two sets of ten. NDCG uses
  binary relevance and a log-base-two rank discount.
- LastMonthFastestGrowersBaseline compares the last four weeks with the
  four before them. Its volume estimate applies that growth rate once more.
  RandomChoiceBaseline samples ten distinct topics uniformly for seeds
  0 through 99. Its volume estimate carries forward last month's count.
- MAE and MAPE use four-week totals over all eligible topics. MAPE excludes
  zero actuals and is null when no denominator exists. The report includes
  denominator counts. Average across seeds per date, then equally across
  the five dates with defined scores. The forecast windows overlap.
- The synthetic results exercise the pipeline. Their predictive performance
  cannot establish competition performance or production effectiveness.

## API

All three routes start with `/api/v1/agents/trend-scout/trends`.

| GET suffix | Result |
| --- | --- |
| `/top` | Up to ten eligible, positively growing topics with weekly series and intervals |
| `/{topic_id}` | Topic details and up to ten creators by observed post count |
| `/evaluation` | Latest five-date scores and averages |

Send a bearer token for every request. The default is DEMO_SEED. Evaluations require a brand, agency or admin account. Append
`?source=BENCHMARK_CSV` with an ADMIN bearer token to read a competition
snapshot. No OAuth records are read. Missing, corrupt or mismatched reports
return 503. Unknown topic IDs return 404. IDs are local to a fitted mapper.
The input CSV has no brand links, so `brand_data_available` is false and
`related_brands` is empty. Creator counts cover all posts before the origin,
including any first partial week excluded from the weekly chart.

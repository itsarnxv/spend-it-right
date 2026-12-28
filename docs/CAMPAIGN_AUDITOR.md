# Campaign Auditor

The auditor reports irregular history signals and compares caption content
with a campaign brief. A spike, a pause or a shift in content can have
ordinary explanations. Review the underlying context with the creator
before making a decision.

## Build and run

Use an activated project environment from the repository root. Follow the
[Trend Scout guide](TREND_SCOUT.md) first if the matching topic mapper
and JSON report are missing. The auditor reuses Agent 2's guarded caption
encoder code. It does not require forecast outputs. No new dependencies
are needed after Prompt 04.

```powershell
python -m ml_engine.agents.campaign_auditor data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

For an official competition dataset, run Trend Scout and Campaign Auditor
against the same validated CSV without `--demo`. Both accept `--root` for
a separate workspace. The CLI uses seed 42 by default. It prints the
evaluation and exits with failure if either overall F1 or ROC-AUC fails
to exceed the largest-jump baseline.

The job publishes `artifacts/campaign_auditor/<source>.json` atomically.
This ignored file contains normalized captions for exact phrase matching,
the vocabulary, creator vectors, original history signals and the aggregate
benchmark. Treat the files as source data. Only aggregate results and
brief-specific evidence are exposed through FastAPI. The API refreshes its
cached snapshot on file replacement. Rerun the offline jobs to change data.

## Try a brief

Use `POST /api/v1/agents/campaign-auditor/audit/creators` or the shorter
`POST /api/v1/audit/creators`. Send one to 50 unique creator IDs from one
source. The example deliberately includes an avoid-list match.

```powershell
$api = "http://127.0.0.1:8000/api/v1/agents/campaign-auditor"
$body = @{
    creator_ids = @("DEMO_SEED:0001", "DEMO_SEED:0002")
    brief = @{
        target_topics = @("speedrunning")
        target_audience = "gaming"
        things_to_avoid = @("#SpeedRunning")
    }
} | ConvertTo-Json -Depth 4
Invoke-RestMethod "$api/audit/creators" -Method Post -ContentType "application/json" -Body $body
Invoke-RestMethod "$api/evaluation"
```

Send a bearer token for every request. The default is DEMO_SEED. Audits and evaluations require a brand, agency or admin account. Append `?source=BENCHMARK_CSV` with an ADMIN bearer
token to query an official snapshot. OAuth inputs are excluded. A missing
or invalid snapshot returns 503. An unknown creator fails the batch with
404. Invalid fields, duplicate IDs and empty topic lists return 422.

## Interpreting one result

- **ABNORMAL_SPIKE** compares log performance and log performance per
  follower against up to ten strictly earlier observations, requiring five.
  Rolling median and MAD residuals, Isolation Forest and novelty-mode Local
  Outlier Factor contribute to the score. Two consecutive elevated posts
  within 14 days strengthen the evidence. The displayed ratios use
  one-count smoothing.
- **HISTORY_GAP** reports the longest gap, the median interval, IQR and
  the missing span's share of the observed timeline. The score combines
  the share with the excess above the median plus twice the IQR.
- **RECENT_TOPIC_SHIFT** compares the last five posts to the preceding
  history using cosine distance between mean frozen caption embeddings and
  base-two Jensen-Shannon divergence between topic distributions.
- **BRIEF_MISMATCH** indicates limited caption overlap with the brief.
  Normalize and average TRAIN-vocabulary TF-IDF caption vectors, then
  compute cosine similarity against the requested topics and audience text.
  A weighted score below 0.10 triggers this flag. Topics receive 75% weight
  and audience language 25%. Unseen words supply no matching evidence.
  This measures language overlap. Audience demographics remain unverified.
- **AVOID_LIST_CONFLICT** reports counts of normalized whole phrases within
  individual captions. Case and surrounding punctuation are ignored. A
  match sets hard violation to 1 and fit to zero. Review quoted phrases
  in context, including possible negation. Brief flags never change risk.

Trust Risk is the logistic calibration of the strongest of the three
history signals on a balanced synthetic challenge. It describes similarity
to those alterations. Real-world prevalence and intent are unknown.
The API uses TRUSTED below 0.25, CAUTION from 0.25 to below 0.70, and
HIGH_RISK at 0.70 and above. These review bands are independent of the
benchmark's binary F1 decision threshold.

## Reproducing the benchmark

1. Use the global TRAIN-only mapper from Prompt 03. Its vocabulary can
   include earlier captions of creators later held out from auditor fitting.
   Assign eligible creators with at least 15 TRAIN posts over six weeks
   to disjoint groups by seeded shuffle. Use 40% for reference models and
   donor posts, 30% for calibration and the remainder for evaluation.
2. Fit the outlier models only on guarded original reference TRAIN records.
   Calibrate on original and altered calibration TRAIN histories. Select
   each method's single best F1 threshold using these calibration pairs.
   The baseline takes the largest ratio between adjacent posts or mean
   results over adjacent 14-day windows, with a denominator floor of one.
3. Evaluate reserved creators with FINAL_TEST activity using their complete
   history as of dataset end. These are retrospective audits. Preserve
   original spikes and gaps in the negative controls. Each original is
   paired with each of three independently altered copies. Overall counts
   therefore include three comparisons per original creator. All copies
   stay in memory and are excluded from served creator profiles.
4. SPIKE_5X_2WK multiplies performance by five for every post inside a
   sampled 14-day half-open interval containing a nonzero outcome.
   DELETE_ONE_THIRD removes every post within a sampled internal third of
   elapsed time, retaining at least six observations. TOPIC_SWAP_LAST_5
   replaces the last five observations using five distinct earlier donor
   posts from a single absent topic in the most distant fifth by cosine
   distance. The recipient's identity and publication slots are preserved.
   Caption, topic, embedding, result and follower count come from the donor.
   Ineligible alterations stop the run with an error.
5. Read precision, recall, F1 and ROC-AUC from the
   [evaluation API](http://127.0.0.1:8000/api/v1/agents/campaign-auditor/evaluation).
   Scores measure detection of any injected change in each challenge group.
   They do not measure correct identification of the exact alteration label
   or performance on independently verified real-world cases.

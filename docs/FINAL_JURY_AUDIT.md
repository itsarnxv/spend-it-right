# Spend It Right · Final jury audit

## Decision

**Ready for a controlled local demonstration.** Use the fixed-seed dataset for model results and disposable accounts for the campaign rehearsal. Official competition performance and production integrations remain unverified. Each pass used the same repository and preserved the existing test assertions.

## Evidence and scope

| Check | Local result |
|---|---|
| Full Python suite with PostgreSQL, Redis and optional Neo4j | 136 passed in 138.33 seconds, zero failures, errors or skips. JUnit at `.cache/jury/pytest.xml` |
| Frontend | 44 passed across nine Vitest files, including two live proxy checks. TypeScript, ESLint, Prettier and production build passed |
| Python quality | Ruff lint and formatting passed on 162 files |
| Model reproducibility | Two fresh MiniLM runs produced identical parsed JSON for all four reports in `.cache/jury/artifacts` and `.cache/jury-final/artifacts` |
| Service checks | Compose rebuilt the API, workers and frontend. Alembic detected no drift. ARQ health passed. PostgreSQL and Redis responded through port 5173. Neo4j was stopped after testing. PostgreSQL remains on host port 15432 |
| Access | OpenAPI inventory exercised every protected operation without credentials. The API rejected anonymous calls with 401. The rebuilt proxy separately returned 401 on six ad, agent and provider requests |
| Browser | Local Chrome, production build, temporary database. Screens 01–25 at 1440, 768 and 375 pixels, plus registration, creator monitoring and counterfactual analysis |

The browser run checks real application requests on the exercised paths, page errors, console warnings, failed HTTP responses and document overflow. It does not prove every combination of permissions and third-party responses. Negative API tests deliberately exercise expected 4xx and unavailable-service responses.

## What changed

Each path below is relative to the repository root. In rows listing several files, the folder at the start applies to each filename.

### 1 · Access, reliability and API contracts

- `backend/app/api/v1/` — `trend_scout.py`, `influencer_intel.py`, `campaign_auditor.py`, `social.py`. Anonymous demo reads and audits now require an active session, as does the Screen 12 provider inventory. Reports and audits enforce the relevant matrix roles. Benchmark access remains admin-only. Public TrustGate passports, unpaid reviews, health, auth entry points, callbacks and tracking retain their intended contracts.
- `backend/app/connectors/base.py` strips access-log query strings and covers refresh tokens, ID tokens, bearer values and TOTP provisioning URIs in request redaction. OAuth and enrollment secrets remain encrypted at rest. Authorized setup must show the enrollment secret once. Keep that screen off the projector.
- `frontend/src/services/session.tsx` avoids a predictable anonymous refresh failure when the browser has no sign-in marker. Clearing local storage now requires signing in again. `frontend/tests/unit/Foundation.test.tsx` checks forbidden navigation destinations alongside direct URL denial.
- `tests/backend/` — `conftest.py`, `test_trend_scout_api.py`, `test_influencer_intel_api.py`, `test_campaign_auditor_api.py`, `test_screens.py`. Offline report tests sign actual access tokens and substitute the two identity lookups. They retain payload checks, anonymous 401 assertions and add signed brand 403 assertions for official data. Integration tests exercise real roles, anonymous OpenAPI coverage, denied writes and log redaction.
- Existing checks cover admin registration denial, session revocation, consent removal, administrator-only product decisions, disclosure, and human approval plus product verification before activation. The [role matrix](RBAC_MATRIX.md) remains authoritative.

### 2 · Model integrity

- `ml_engine/agents/trend_scout/schemas.py` and `tests/ml/test_trend_scout.py` reject inconsistent weekly bands, eight-week eligibility and four-week growth in published snapshots. The previous schema could accept inconsistent numbers.
- `ml_engine/planner/optimizer.py`, `ml_engine/planner/pricing.py` and `tests/ml/test_planner.py` reject noninteger follower counts, including booleans, and avoid converting arbitrary integer prices to floating point.
- `scripts/audit_demo.py` previously checked average ranking precision. It now also checks ARIMA on each date across all five metrics, exact alteration identities, allocation uniqueness, interval ordering, reserve reconciliation, selection reasons, five alternatives, risks and sensitivity.
- Inspected `ml_engine/data/splits.py`, the agent training pipelines and `ml_engine/planner/tune_weights.py`. Frozen topics use training captions only. Eligibility requires ten observations in the preceding eight weeks. Creator features exclude simultaneous and future outcomes. The log target is the difference of two log1p terms, equivalent to the required log ratio. Calibration and planner weight search use tuning observations. The final 56 days stay outside fitting, as do the previous 56 days for model training. No holdout-driven retuning was performed.

### 3 · Interface and visualizations

- `frontend/src/styles/` — `foundation.css`, `index.css`, `workspace.css`, `institutional.css`, `intelligence.css`, `creators.css`, `campaigns.css`, `trustgate.css`, `operations.css`. Replaced decorative purple backgrounds with navy, light slate and white surfaces. Tightened cards, strengthened active navigation and focus states, aligned tabular numbers, and styled evidence panels and budget changes. Entry points and brand assets are `frontend/src/app/routes/App.tsx`, `frontend/tailwind.config.js`, `frontend/public/mark.svg` and `frontend/src/StatusPage.tsx`.
- Under `frontend/src/modules/`, `Landing.tsx` shows a creator photograph. Pricing and follower tiers stay in campaign planning. `dashboard/Dashboard.tsx` and `authentication/Account.tsx` use the shared design.
- `frontend/src/modules/trend-explorer/Explorer.tsx` adds weekly change against four weeks earlier to interval tooltips. `frontend/src/modules/knowledge-graph/Graph.tsx` animates zoom and reset with reduced-motion support, retains keyboard inspection, and directs empty workspaces to collection status. `frontend/src/modules/advertisement-intelligence/Ads.tsx` retains observation-only comparisons.
- `frontend/src/TrustPassport.tsx` gives the seven checks, expandable references and limitations a ledger layout. No overall product score is computed. Paid posts and independent sample reviews remain separate.
- `frontend/src/modules/campaigns/` — `Shared.tsx`, `Studio.tsx`, `Planner.tsx`, `Allocation.tsx`, `Monitor.tsx`, `Report.tsx`. Added stage guidance, a verification blocker, immediate budget differences and post-solve allocation changes. Stale approvals disappear on edit. Selected and rejected creators have evidence drawers. The existing D3 flow, checklist, explicit approval dialog and separate activation remain intact.

### 4 · Copy, dates and financial values

- Scanned application, test and documentation files matching Python, TypeScript, TSX and Markdown. Retained HTML input hints and intentional empty scaffolding. No sample filler phrases, unfinished-work markers or definitive wrongdoing claims were found in the targeted scan.
- `frontend/src/services/format.ts`, `frontend/src/components/ui/index.tsx` and `frontend/src/components/ui/Intelligence.tsx` centralize display labels, INR grouping, UTC date rendering and percentage helpers. Missing monetary data remains distinct from zero. Enum values still go to the API.
- `frontend/src/modules/operations/` — `Admin.tsx`, `Command.tsx`, `Settings.tsx`, `Shared.tsx`. Replaced raw roles, source names, status codes, audit labels, calibration windows, alteration identifiers and profile JSON. The first strict browser sweep caught a remaining FINAL_TEST heading. It now reads “Final test”.
- `frontend/src/modules/creator-network/` — `Discovery.tsx`, `Passport.tsx`, `Profile.tsx`, `Shared.tsx`. Unified pricing ranges, rates, percentages and collaboration dates. Campaign messages now show Indian currency, including the exact shortfall. Standardized TrustGate terminology and “Verified (Limitations Apply)”.
- `frontend/tests/unit/` — `Campaigns.test.tsx`, `Foundation.test.tsx`, `Format.test.ts`, `Operations.test.tsx`. Added assertions for rate limits, blocked selection, the live budget difference, readable errors, labels and dates. Initial formatting drift in the session file was corrected. Both integration checks skipped in the first local Vitest invocation were enabled for subsequent runs.
- Corrected access and setup guidance in `README.md`, `docs/API_CONVENTIONS.md`, `docs/ARCHITECTURE_DECISIONS.md`, `docs/TREND_SCOUT.md`, `docs/INFLUENCER_INTEL.md`, `docs/CAMPAIGN_AUDITOR.md` and `PROJECT_STATUS.md`.

### 5 · Rehearsal results

The final Chrome run passed with no observed console warnings or errors, HTTP failures, raw uppercase enum keys in the inspected screen text, or document overflow. Keyboard inspection, neighbor expansion, zoom, reset, all three benchmark tabs, recalculation, the disabled activation control, approval, activation, the creator view and a counterfactual simulation were exercised. An earlier empty graph was checked separately. The local test harness is in `.cache/ui-check/jury.py` and `.cache/ui-check/jury.cjs`. These files and the standalone [11-screen walkthrough](../.cache/jury/Walkthrough.html) are local audit outputs, excluded from version control. All eleven images and Next transitions were checked in Chrome.

The automated [Gaming Headset case](../tests/backend/test_headset.py) uses a separate disposable database. The brand submitted test documents. The admin recorded all seven checks, verifying two with fixture references and marking the other five incomplete. The passport disclosed limitations. Creators applied and consented before matching. The fixture uses one known topic and fitted agent components. Creator D's injected spike triggered a trust exclusion at both ₹10,00,000 and ₹6,00,000. A human approval record preceded activation. The selected creator received a sample and submitted an independent unpaid review. Disclosed publications, a tracked redirect, one signed test purchase for ₹4,999, two creator-submitted ripple links, autopsy evidence, regret and the exclusion simulation passed. No actual sale or spend occurred.

The Chrome rehearsal uses a different pool of test accounts and a separate completed campaign for reporting. Its screenshots must not be presented as evidence for the headset purchase. The full competition-style evaluation below is a third, offline exercise.

## Benchmark scorecard

**Demo Seed only.** There were 16,800 posts, 320 creators, 12,397 training captions, 60 frozen MiniLM topics and 100 random seeds. The dates below are UTC. Averages use the five origins.

| Method | Precision@10 | Recall@10 | NDCG@10 | Volume MAE | MAPE |
|---|---:|---:|---:|---:|---:|
| ARIMA | 0.6400 | 0.6400 | 0.7060 | 2.6325 | 16.75% |
| Damped Holt | 0.5200 | 0.5200 | 0.6106 | 2.9083 | 18.40% |
| Last month's fastest growers | 0.0400 | 0.0400 | 0.0660 | 7.1437 | 43.12% |
| Random choice | 0.1646 | 0.1646 | 0.1697 | 3.8400 | 23.33% |

| Origin | ARIMA precision | Last month | Random |
|---|---:|---:|---:|
| 4 Jan 2025 | 0.70 | 0.00 | 0.173 |
| 11 Jan 2025 | 0.70 | 0.00 | 0.167 |
| 18 Jan 2025 | 0.60 | 0.10 | 0.170 |
| 25 Jan 2025 | 0.70 | 0.00 | 0.154 |
| 1 Feb 2025 | 0.50 | 0.10 | 0.159 |

ARIMA beat both baselines on all five metrics on every date. These overlapping forecast windows are correlated.

| Influencer Intel | Tuning coverage | Final coverage | Final pinball q10 / q50 / q90 |
|---|---:|---:|---|
| History only | 80.06% | 75.78% | 649.29 / 2,107.07 / 2,047.97 |
| With draft | 80.06% | 77.57% | 677.32 / 2,077.24 / 1,943.78 |

Both overall coverage values meet the strict 75–85% criterion. The calibration target is 80%. Temporal shift can affect future coverage.

| Synthetic alteration | Auditor F1 | Jump F1 | Auditor ROC-AUC | Jump ROC-AUC |
|---|---:|---:|---:|---:|
| Overall | 0.9479 | 0.6966 | 0.9808 | 0.6535 |
| Fivefold spike over 14 days | 0.8901 | 0.8597 | 0.9424 | 0.7799 |
| Contiguous third removed | 0.9746 | 0.3311 | 1.0000 | 0.4506 |
| Last five posts swapped | 0.9746 | 0.7885 | 1.0000 | 0.7299 |

The paired evaluation used 96 held-out creators. Real-world alerts indicate irregular history signals requiring review.

**Planner** passed all five constraints in 20 of 20 budget tests, including 17 seeded random values. The separate full-agent run selected 20, 15 and 5 creators at ₹10,00,000, ₹6,00,000 and ₹2,00,000 respectively. Each spent its available budget in this dataset. Partial spend is permitted and tested separately. A ₹19,999 budget for four eligible ₹5,000 creators reports the ₹20,000 minimum and ₹1 shortfall. The rate-card boundary tests cover every transition. Marketplace pricing requires an explicit configured rate.

## Unresolved warnings and launch dependencies

- Nano-tier tuning coverage reached 85.80% in both contexts. Mid-tier history-only final coverage fell to 69.13%. Spike recall was 84.38% against 98.96% for Largest Jump. Preserve these diagnostics and investigate with fresh validation data.
- The winning tuning trial among 27 had mean relative regret of 69.32%. The integer optimizer satisfies its mathematical constraints, but forecast quality and realized return remain business risks. Never promise ROI.
- The official CSV is pending. Keep official, demo, public ad and authorized account data isolated. Public ad counts cannot establish private spend, targeting, impressions or conversions.
- Live mode requires approved OAuth applications, provider credentials, redirect configuration, consent, optional Meta Ad Library access, deployment secrets, a current campaign signal publisher, a configured signed merchant webhook and real checkout validation. Email recovery, payment processing, external notifications and payout delivery remain incomplete. No live provider call or real financial transaction was required for this audit.

## Five-minute jury click path

Prepare a signed-in brand tab, the offline walkthrough and a terminal with the headset test result. Use [local setup and benchmark commands](DEMO_RUNBOOK.md). The walkthrough is a set of labeled captures. The test database is removed after the run, so do not try to open its campaign IDs in the live workspace.

| Time | Action | What to show |
|---|---|---|
| 0:00–0:30 | Open [home](http://127.0.0.1:5173/), select **Explore Platform**, then show the three ways to join. | Introduce creator discovery, campaign planning and measurement. |
| 0:30–1:10 | Open [Trend Explorer](http://127.0.0.1:5173/trends), select an eligible topic, hover a dashed point and toggle the comparison. | Point out the Demo Seed label, observed line, interval and change from four weeks earlier. Use capture 02 if reports are unavailable. |
| 1:10–1:55 | Open [AI Command Center](http://127.0.0.1:5173/ai-command-center), select one date, then Influencer Intel and Campaign Auditor. | Explain the baselines, overall coverage, subgroup caution and synthetic challenges. Capture 03 and this scorecard work offline. |
| 1:55–2:35 | Select captures 04 and 05, then show [Campaign Studio](http://127.0.0.1:5173/campaigns/new) and click Product Verification. | Explain incomplete checks, the TrustGate blocker and why a human approves. |
| 2:35–3:35 | Show captures 06 and 07. Scroll through the allocation flow, alternatives and checklist. | Explain ₹10,00,000 to ₹6,00,000, the five caps and approval. Show the passed headset test for the separate Creator D rejection. |
| 3:35–4:15 | Show captures 08 and 09 and the test result. | Separate unpaid review from disclosure. Trace the two evidence-backed replies and the signed ₹4,999 test purchase in the automated case. |
| 4:15–5:00 | Open captures 10 and 11 and scroll to the regret panel. | Distinguish tracked purchases from estimates. Explain removing a creator, hindsight regret and the limits of synthetic evidence. |

## Repeat verification

Run from the repository root with the project environment installed. Use the [runbook](DEMO_RUNBOOK.md) for migrations, model publication and the four offline training commands. Enable the graph profile before running the Python suite.

```powershell
docker compose --profile graph up -d --wait
$env:RUN_INTEGRATION = "1"
$env:RUN_NEO4J = "1"
$env:LOKY_MAX_CPU_COUNT = "4"
.venv\Scripts\python.exe -m pytest -q --tb=short
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
.venv\Scripts\python.exe -m scripts.audit_demo .cache/jury-final
Set-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run test
npm.cmd run lint
npm.cmd run format:check
npm.cmd run build
```

The audit command requires the four reports in the supplied directory. For a fresh checkout use the output directory from the benchmark commands. Run the headset test separately with `.venv\Scripts\python.exe -m pytest -v tests/backend/test_headset.py` after setting the integration flag.

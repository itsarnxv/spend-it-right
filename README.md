<a name="top"></a>

<div align="center">
  <img src="docs/assets/hero-banner.svg" alt="Spend It Right Banner" width="100%" />
  <h1>Spend It Right</h1>
  <p>
    <a href="https://spend-it-right-ruddy.vercel.app"><img src="https://img.shields.io/badge/Live%20Demo-Vercel-FFE14D?style=flat-square&amp;labelColor=151515" alt="Live Demo" /></a>
    <a href="https://api-production-46d9f638.up.railway.app/docs"><img src="https://img.shields.io/badge/API%20Docs-Railway-8CEEFF?style=flat-square&amp;labelColor=151515" alt="API Docs" /></a>
  </p>

**Live Global Deployment:** [Spend It Right](https://spend-it-right-ruddy.vercel.app)

  <p><em>Autonomous Influencer Marketing Intelligence, Predictive ML, Product Verification &amp; Mathematical Budget Optimization.</em></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.11%2B-FFE14D?style=flat-square&amp;labelColor=151515" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/FastAPI-8CEEFF?style=flat-square&amp;labelColor=151515" alt="FastAPI" />
    <img src="https://img.shields.io/badge/React-18-B18CFE?style=flat-square&amp;labelColor=151515" alt="React 18" />
    <img src="https://img.shields.io/badge/TypeScript-FF85E4?style=flat-square&amp;labelColor=151515" alt="TypeScript" />
    <img src="https://img.shields.io/badge/Vite-FFE14D?style=flat-square&amp;labelColor=151515" alt="Vite" />
    <img src="https://img.shields.io/badge/Tailwind%20CSS-8CEEFF?style=flat-square&amp;labelColor=151515" alt="Tailwind CSS" />
    <img src="https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-B18CFE?style=flat-square&amp;labelColor=151515" alt="PostgreSQL 16 + pgvector" />
    <img src="https://img.shields.io/badge/Redis-7-FF85E4?style=flat-square&amp;labelColor=151515" alt="Redis 7" />
    <img src="https://img.shields.io/badge/Neo4j-5-FFE14D?style=flat-square&amp;labelColor=151515" alt="Neo4j 5" />
  </p>
  <p>
    <img src="https://img.shields.io/badge/CatBoost-8CEEFF?style=flat-square&amp;labelColor=151515" alt="CatBoost" />
    <img src="https://img.shields.io/badge/Google%20OR--Tools-ILP-B18CFE?style=flat-square&amp;labelColor=151515" alt="Google OR-Tools ILP" />
    <img src="https://img.shields.io/badge/statsmodels-Prophet%20optional-FF85E4?style=flat-square&amp;labelColor=151515" alt="statsmodels Prophet optional" />
    <img src="https://img.shields.io/badge/Sentence--Transformers-FFE14D?style=flat-square&amp;labelColor=151515" alt="Sentence-Transformers" />
    <img src="https://img.shields.io/badge/Groq-SSE%20Copilot-8CEEFF?style=flat-square&amp;labelColor=151515" alt="Groq SSE Copilot" />
  </p>
  <p>
    <img src="https://img.shields.io/badge/25%20screens-4--role%20RBAC-B18CFE?style=flat-square&amp;labelColor=151515" alt="25 screens 4-role RBAC" />
    <img src="https://img.shields.io/badge/pytest-179%20passed-FF85E4?style=flat-square&amp;labelColor=151515" alt="pytest 179 passed" />
    <img src="https://img.shields.io/badge/Vitest-84%20passed-FFE14D?style=flat-square&amp;labelColor=151515" alt="Vitest 84 passed" />
  </p>
  <p>
    <a href="#overview">Overview</a> •
    <a href="#architecture">Architecture</a> •
    <a href="#ml-and-math">ML &amp; Math</a> •
    <a href="#ui-showcase">UI Showcase</a> •
    <a href="#quickstart-reproduce-main-results-1-command">Quickstart</a> •
    <a href="#rbac-and-security">RBAC &amp; Security</a> •
    <a href="#repository-structure">Repository Structure</a>
  </p>
</div>

## Submission Links

- [Live prototype](https://spend-it-right-ruddy.vercel.app) · [API docs](https://api-production-46d9f638.up.railway.app/docs)
- [Technical report source](docs/SPEND_IT_RIGHT_REPORT.md) · PDF submitted separately
- **Demo video** · URL pending

## Quickstart: Reproduce Main Results (1 Command)

Use **Python 3.11+** from the repository root. No pip install, environment file, network connection, model download, API key, Docker or database is required.

```sh
python scripts/reproduce_results.py
```

Expect **39/39 rows matched** and exit code **0**. The [scorer](scripts/reproduce_results.py) recomputes metrics from saved synthetic predictions, ranks the tuning trials, checks the allocations and compares results at the precision in [the reference table](results/metrics.json). It writes full-precision scores and any differences to `output/reproduce/metrics.json`. A mismatch returns a nonzero exit code.

| Experiment | Expected result |
| --- | --- |
| Trend Scout, five origins | ARIMA P@10 and R@10 **0.6400**, NDCG@10 **0.7060**, MAE **2.6325**, MAPE **16.75%** |
| Influencer Intel, 2,176 final posts | History coverage **75.78%** and draft coverage **77.57%** for nominal 80% intervals |
| Campaign Auditor vs. Largest Jump | Mixed F1 **0.9479 vs. 0.6966**, ROC-AUC **0.9808 vs. 0.6535** |
| Spending Planner | **20/20** budgets feasible. Full-agent plans select **5 / 15 / 20** creators at ₹2 / 6 / 10 lakh with zero reserve |
| Separate tuning-window diagnostic | **5 / 15 / 24** creators at the same budgets, **15/15** constraints passed, hindsight regret **85.37% / 71.93% / 61.10%** |

The two plans use different forecast inputs and evaluation windows. See [validation diagnostics](docs/VALIDATION_DIAGNOSTICS.md) and [full benchmark tables](#verified-benchmarks). These numbers measure synthetic performance. The hosted services, staging purchase and UI walkthrough are separate checks.

**Optional full rebuild** · To regenerate predictions and solve plans from scratch, use a virtual environment (tested on Python 3.13). The first run downloads the pinned MiniLM model unless already cached. No service credentials are required.

```sh
python -m pip install -r scripts/requirements-reproduce.txt
python scripts/reproduce_results.py --rebuild
```

This writes new evidence under `output/reproduce/` and leaves the reference files intact. Numerical differences across ML runtimes are reported. Use the default command for a repeatable offline comparison.

## Data Sources, Licences & Saved Predictions

| Source | Distribution and use |
| --- | --- |
| [Synthetic benchmark](ml_engine/data/synthetic_benchmark.py), seed 42 | Project-generated, 320 fictional creators and 16,800 posts. The generator and derived results are included for review. No third-party raw data or download script is required. |
| [Predictions](results/predictions.json) and [validation evidence](results/validation.json) | Synthetic forecasts, outcomes, risk scores, trials and allocations. The [data guide](data/README.md) documents the fields, licences and scoring. |
| Official CSV, social accounts and provider feeds | Excluded from the experiments and Git distribution. Official data has not been supplied. Live access depends on consent and provider terms. |

## Overview

**A gaming headset campaign has ₹10,00,000 to spend. What changes if the budget drops to ₹6,00,000?** Spend It Right lets a brand review product evidence, see how much uncertainty surrounds each creator’s forecast, and recalculate a feasible plan before approving it. After publication, the team can compare actual results with the forecast and trace purchases to individual links or codes.

The [Gaming Headset integration test](tests/backend/test_headset.py) runs that scenario end to end. The [demo runbook](docs/DEMO_RUNBOOK.md) explains how to present it.

| Traditional influencer search | Spend It Right |
| --- | --- |
| Sort by follower count | Predict next-post performance relative to the creator’s history and show a calibrated 80% interval. |
| Take a claim or a sudden spike at face value | Inspect irregular history signals and review each product claim against the TrustGate evidence. |
| Guess a budget or ask a language model to split it | Solve an integer program under hard constraints. See rejected alternatives and unspent funds. |
| Report views as the outcome | Measure tracked purchases and revenue separately from estimates. Compare the chosen allocation with a feasible hindsight plan. |

### Platform capabilities

| Workflow | What you can do |
| --- | --- |
| **Predict and allocate** | [Trend Scout](docs/TREND_SCOUT.md) ranks growing topics. [Influencer Intel](docs/INFLUENCER_INTEL.md) estimates a creator’s next result. [Campaign Auditor](docs/CAMPAIGN_AUDITOR.md) checks history, brief fit and exclusions. The [Spending Planner](docs/SPENDING_PLANNER.md) turns these signals into a reviewable allocation. |
| **Review a product** | [TrustGate](docs/TRUSTGATE.md) tracks identity, documentation, claims, certification, review patterns, reputation and independent testing. An admin records the decision. The passport lists evidence and limitations for each check without a composite score. A creator can submit an unpaid Truth Review after receiving a sample. Paid deliverables stay separate. |
| **Follow the market** | [Intelligence workers](docs/INTELLIGENCE.md) **observe → understand → remember → compare → learn → recommend**. Explore graph neighbors, inspect the evidence behind ripple chains and compare public ad activity. Public library records expose no private spend, impression or conversion figures. |
| **Measure a campaign** | [Tracking and analytics](docs/CAMPAIGNS.md) connect UTM links and promo codes to direct events. Model-attributed impact remains separate and can be unavailable. Replay a creator exclusion, then explore Creator Time Machine, Campaign Autopsy, Audience Fatigue, Creator Collaboration Finder and Budget Regret. |
| **Ask about the current page** | The [Copilot](backend/app/services/copilot_service.py) streams Groq replies over server-sent events (SSE). The server checks the viewer’s role and record access before preparing a page summary. The model can explain an existing forecast or plan. It cannot change a forecast, approve a product or spend money. Check generated explanations against the source panels. |

## Architecture

The browser talks to FastAPI. Scheduled jobs collect permitted observations. Offline model runs publish source-specific reports, and the planner consumes validated inputs. The [architecture decisions](docs/ARCHITECTURE_DECISIONS.md) and [API conventions](docs/API_CONVENTIONS.md) document the boundaries.

```mermaid
flowchart TB
    CSV["Benchmark CSV"] --> Split["Validate and split by time"]
    subgraph ML["Prediction and allocation"]
        Split --> Trend["Agent 1<br/>Trend Scout"]
        Split --> Intel["Agent 2<br/>Influencer Intel"]
        Split --> Audit["Agent 3<br/>Campaign Auditor"]
        Trend & Intel & Audit --> Plan["OR-Tools ILP planner"]
        Plan --> WhatIf["Counterfactual engine"]
    end
    Social["Instagram / YouTube OAuth<br/>Public ad library"] --> Jobs["ARQ workers<br/>Redis Streams diagnostics"]
    Jobs --> PG[("PostgreSQL 16<br/>+ pgvector")]
    Jobs --> Graph[("Marketing Knowledge Graph<br/>Neo4j or PostgreSQL edges")]
    Events["UTM redirects<br/>Promo webhooks"] --> API
    PG <--> API
    Graph --> API
    Plan & WhatIf --> API
    subgraph Service["FastAPI"]
        API["API routes and services"] --- Auth["JWT + 2FA<br/>Four-role RBAC"]
        API --- Vault["AES-256-GCM<br/>token vault"]
        API --- Chat["Groq Copilot<br/>SSE stream"]
    end
    API <--> UI["React 18 · 25-screen Neo-Brutalist UI"]
```

[ARQ](workers/main.py) schedules social sync every five minutes and the intelligence cycle every fifteen. Its startup check reads a diagnostic Redis stream. PostgreSQL is the default graph store. The optional Neo4j backend uses the same [repository interface](backend/app/graph/).

### Campaign approval path

```mermaid
flowchart LR
    A{"Product approval<br/>current?"} -->|No| B["Hold promotion"]
    A -->|Yes| C["Check consent<br/>and plan"]
    C --> D{"Brand<br/>approves?"}
    D -->|Revise| C
    D -->|Yes| E["Lock snapshot"]
    E --> F["Activate<br/>separately"]
```

A public product listing is distinct from a spending authorization. Campaign activation checks the product and the approved plan. A published deliverable also needs advertising disclosure verification.

## UI showcase

Open any image at full size. These **1440 × 900** captures use the actual React screens. Trend Explorer reads the synthetic benchmark. The campaign, graph, passport and collection panels use the isolated Gaming Headset test fixture. Its document checks and tracking events are test records, with no real certification, connected account or advertiser spend.

<table align="center">
  <tr>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/01-landing.png"><img src="docs/assets/screenshots/01-landing.png" width="100%" alt="Landing and SVG intro — The landing page after the SVG reveal." /></a>
      <br /><strong>Landing and SVG intro</strong><br />The landing page after the SVG reveal.
    </td>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/02-trend-explorer.png"><img src="docs/assets/screenshots/02-trend-explorer.png" width="100%" alt="Trend Explorer — Weekly counts, four-week forecast and 80% band." /></a>
      <br /><strong>Trend Explorer</strong><br />Weekly counts, four-week forecast and 80% band.
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/03-spending-planner.png"><img src="docs/assets/screenshots/03-spending-planner.png" width="100%" alt="Spending Planner — Trace ₹6,00,000 across tiers, creators and reserve." /></a>
      <br /><strong>Spending Planner</strong><br />Trace ₹6,00,000 across tiers, creators and reserve.
    </td>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/04-knowledge-graph.png"><img src="docs/assets/screenshots/04-knowledge-graph.png" width="100%" alt="Marketing Knowledge Graph — Explore a filtered network of posts and campaigns." /></a>
      <br /><strong>Marketing Knowledge Graph</strong><br />Explore a filtered network of posts and campaigns.
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/05-trustgate-passport.png"><img src="docs/assets/screenshots/05-trustgate-passport.png" width="100%" alt="Product Trust Passport — See which checks have evidence and which remain open." /></a>
      <br /><strong>Product Trust Passport</strong><br />See which checks have evidence and which remain open.
    </td>
    <td width="50%" align="center">
      <a href="docs/assets/screenshots/06-intelligence-center.png"><img src="docs/assets/screenshots/06-intelligence-center.png" width="100%" alt="Intelligence Center — Inspect each stage and see why a source is restricted." /></a>
      <br /><strong>Intelligence Center</strong><br />Inspect each stage and see why a source is restricted.
    </td>
  </tr>
</table>

[Replay the SVG intro locally](http://127.0.0.1:5173/?replayIntro=1) · [Frontend guide](docs/FRONTEND.md) · [Five-minute walkthrough](docs/FINAL_JURY_AUDIT.md)

## ML and math

### Time boundaries and reproducibility

The [CSV validator](ml_engine/data/ingest.py) expects `creator_id`, `creator_name`, `date`, `caption`, `performance` and `followers`. After deduplication it requires **300 creators, 40 posts per creator, 12,000 unique posts and 12 calendar months** at minimum. It reports missing values, invalid metrics and short histories.

The [partitioner](ml_engine/data/splits.py) uses the last publication in the entire dataset as `T`. Each forecast can use observations available before its origin. The final test window stays out of model fitting and weight selection.

| Split | Publication time | Permitted use |
| --- | --- | --- |
| `TRAIN` | Before `T − 112 days` | Fit caption transforms, topic centroids and models. |
| `TUNING` | From `T − 112 days` up to but excluding `T − 56 days` | Calibrate intervals and validate planner weights. |
| `FINAL_TEST` | From `T − 56 days` through `T`, inclusive | Evaluate frozen models. `SplitGuard` rejects held-out rows in a fit context. |

### Three agents

1. **Trend Scout** embeds training captions with `all-MiniLM-L6-v2`, freezes 60 K-means centroids and labels them with class-based TF-IDF. Later captions use the frozen mapping. A topic needs at least 10 posts in the preceding eight weeks to rank. The forecast compares the next four weeks of post volume with the last four. A TF-IDF + SVD option supports lightweight runs.
2. **Influencer Intel** builds point-in-time features from strictly earlier posts. Its reference is the median of the last ten results, or all prior results for a shorter history. Cold starts use an earlier training-tier median, then the earlier global training median, then zero. [CatBoost](ml_engine/agents/influencer_intel/model.py) fits the 0.10, 0.50 and 0.90 quantiles of this target. XGBoost is not included in this build.

$$
y = \log\left(\frac{\text{result}+1}{\text{usual\_result}+1}\right)
$$

Conformalized quantile regression (CQR) estimates an adjustment on `TUNING`. The implementation keeps the median between the adjusted bounds, transforms back to the original units and clips at zero. The nominal interval is **80%**. The audit requires overall empirical coverage strictly between **75% and 85%**. Individual creator intervals do not establish joint campaign coverage.

3. **Campaign Auditor** combines rolling median and MAD residuals, Isolation Forest, local outlier detection, gaps in publishing and topic drift. It separately checks brief alignment and avoid-list conflicts. The [alteration benchmark](ml_engine/agents/campaign_auditor/benchmark.py) measures detection of deliberately edited histories. An irregular pattern alone cannot establish fraud.

### Spending Planner

The [OR-Tools CP-SAT solver](ml_engine/planner/optimizer.py) assigns binary `x[i,k]` to creator `i`’s first, second and third posts. The selection variable is `z[i] = x[i,1]`. Default marginal weights are `d = (1.00, 0.85, 0.70)`.

$$
\max_{x,z}\ \sum_i\sum_{k=1}^{3}
x_{ik}\,d_k\left(E_i-\lambda\frac{H_i-L_i}{2}-\mu R_i+\gamma G_i\right)
$$

Here $E_i$ is the median prediction, multiplied by brief fit for `BRIEF_ALIGNED`. $H_i$ and $L_i$ are the prediction bounds, $R_i$ is trust risk and $G_i$ is eligible topic growth. [Weight selection](ml_engine/planner/tune_weights.py) uses only `TUNING`. The solver scales utility coefficients to integers and keeps all cost constraints in whole rupees.

**[Pricing modes](ml_engine/planner/pricing.py)** · `COMPETITION_RATE_CARD` uses the table below. `MARKETPLACE_CUSTOM` requires an explicit positive whole-INR rate. Missing custom rates exclude the creator.

| Followers | INR per post |
| --- | ---: |
| Below 10,000 | ₹5,000 |
| 10,000–49,999 | ₹12,000 |
| 50,000–2,49,999 | ₹40,000 |
| 2,50,000–9,99,999 | ₹1,20,000 |
| 10,00,000 and above | ₹3,00,000 |

| Hard constraint | Rule |
| --- | --- |
| 1 · Post order | Buy at most three posts per creator, in order. |
| 2 · Creator count | Select at least four distinct creators or the higher campaign minimum. |
| 3 · Mega cap | At most two selected creators may have 10,00,000 or more followers. |
| 4 · Per-creator spend | Spend at most ₹3,50,000 on any creator. |
| 5 · Total spend | Stay within the budget. Unspent reserve is allowed. |

All five constraints apply across tiers. Before solving, the planner excludes avoid-list conflicts, critical trust blocks, risk scores of 0.70 or higher, and prices above the creator cap. Four eligible ₹5,000 creators give a ₹20,000 floor. The actual minimum depends on the pool. `InfeasibleBudgetError` reports the shortfall or a lack of eligible creators.

### Verified benchmarks

> **Synthetic benchmark · `DEMO_SEED`** — 16,800 posts, 320 creators and 12,397 training captions. The [jury audit](docs/FINAL_JURY_AUDIT.md) records two identical MiniLM runs. These are offline results. The official competition CSV has not been evaluated.

**Trend Scout** · Five weekly origins from 4 January through 1 February 2025 UTC. Random choice averages 100 seeds. Higher ranking scores and lower volume errors are better.

| Model or baseline | Precision@10 | Recall@10 | NDCG@10 | 4-week MAE | MAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| **ARIMA** | **0.6400** | **0.6400** | **0.7060** | **2.6325** | **16.75%** |
| Damped Holt (ETS) | 0.5200 | 0.5200 | 0.6106 | 2.9083 | 18.40% |
| Last month’s fastest growers | 0.0400 | 0.0400 | 0.0660 | 7.1437 | 43.12% |
| Random choice | 0.1646 | 0.1646 | 0.1697 | 3.8400 | 23.33% |

**Influencer Intel** · Empirical 80% interval coverage and held-out pinball loss in the dataset’s performance units.

| Inputs | Tuning coverage | Final coverage | q10 loss | q50 loss | q90 loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| History only | 80.06% | 75.78% | 649.29 | 2,107.07 | 2,047.97 |
| History and draft | 80.06% | 77.57% | 677.32 | 2,077.24 | 1,943.78 |

**Campaign Auditor** · Comparison with the Largest Performance Jump baseline on the same histories.

| Alteration | Auditor F1 | Jump F1 | Auditor ROC-AUC | Jump ROC-AUC |
| --- | ---: | ---: | ---: | ---: |
| **Mixed set** | **0.9479** | **0.6966** | **0.9808** | **0.6535** |
| Multiply results by five for 14 days | 0.8901 | 0.8597 | 0.9424 | 0.7799 |
| Delete a contiguous third of the timeline | 0.9746 | 0.3311 | 1.0000 | 0.4506 |
| Swap the last five posts to an unrelated topic | 0.9746 | 0.7885 | 1.0000 | 0.7299 |

**Planner** · [All five constraints passed in 20/20 budgets](tests/ml/test_planner.py) (100%, three fixed budgets and 17 seeded draws). The [full-agent replay](scripts/audit_demo.py) used the entire synthetic candidate pool.

| Replay budget | Selected creators | Allocated | Reserve |
| ---: | ---: | ---: | ---: |
| ₹10,00,000 | 20 | ₹10,00,000 | ₹0 |
| ₹6,00,000 | 15 | ₹6,00,000 | ₹0 |
| ₹2,00,000 | 5 | ₹2,00,000 | ₹0 |

The gallery’s smaller campaign is a separate eight-applicant test. At ₹6,00,000 it selected five creators and kept ₹69,000 in reserve. The test also checks that Creator D’s injected spike triggers exclusion.

**Where the models struggled.** History-only coverage fell to **69.13%** for mid-tier creators on the final test. Nano-tier tuning coverage was **85.80%**. Spike recall was **84.38%** versus **98.96%** for Largest Jump. Across 27 weight triples and 1,681 tuning outcomes, the selected planner weights produced **0.7642 performance units per INR** and **69.32% mean relative regret**. Feasible allocations can still fall well short of hindsight. See the [recorded limitations](PROJECT_STATUS.md#fresh-minilm-and-or-tools-audit).

## RBAC and security

| Role | Primary workflow | Boundary |
| --- | --- | --- |
| **Brand** | Submit products, compare creators, approve plans and track results | Own campaigns and consented creator data |
| **Influencer** | Connect accounts, manage consent, apply, review samples and deliver posts | Personal analytics, assigned work and own attribution |
| **Agency** | Internal Company Verification & Campaign Officer | Admin-provisioned only. Review independent products and coordinate authorized client campaigns and samples |
| **Admin** | Review evidence, provision officers, manage operations and validate official datasets | Internal CLI provisioning only |

Public registration accepts only Brand and Creator. After applying Alembic revision `011_internal_verifiers`, open **Admin Operations → Users → Provision Company Verifier / Agency** to create a new employee and see existing staff. Use a unique temporary password and ask the employee to change it in Settings after signing in. Existing public Agency accounts do not gain review privileges.

Screen 16 checks the submitter, brand ownership, accepted brand-team membership and evidence uploads before showing private records or accepting a review. All seven checks and the final decision require an independent reviewer. The server records reviewer identity, role and time in append-only history. For the local demo, `agency.demo@spenditright.local` is a login alias for the existing `agency.demo@spenditright.example` account. No password reset is needed.

<details>
<summary><strong>All 25 screens, routes and permissions</strong></summary>

The [RBAC matrix](docs/RBAC_MATRIX.md) is authoritative. The frontend hides denied routes and guards direct visits. The backend checks roles, object ownership, client relationships and current consent.

| # | Screen | Route | BRAND | INFLUENCER | AGENCY | ADMIN | Scoping / Notes |
|---|---|---|---|---|---|---|---|
| 01 | Landing Page | `/` | Allow | Allow | Allow | Deny | Public entry page |
| 02 | Registration & Login | `/login`, `/register` | Allow | Allow | Login Only | Login Only | Public signup accepts Brand and Creator only (403 for internal roles) |
| 03 | Account Type Selection | `/onboarding/role` | Allow | Allow | Deny | Deny | Brand and Creator only |
| 04 | Profile Setup & Onboarding | `/onboarding/profile` | Allow | Allow | Allow | Allow | Role-specific onboarding form |
| 05 | Main Overview Dashboard | `/dashboard` | Allow | Allow (Own) | Allow | Allow | Influencer sees personal metrics & opportunities only |
| 06 | Intelligence Center | `/intelligence` | Allow | Allow | Allow | Allow | Autonomous sync status & data feed |
| 07 | Trend Explorer | `/trends` | Allow | Allow | Allow | Allow | Trend Scout 4-week forecasts |
| 08 | Advertisement Intelligence | `/ad-intelligence` | Allow | Deny | Allow | Allow | Public ad library only (no fabricated private spend) |
| 09 | Marketing Knowledge Graph | `/knowledge-graph` | Allow | Deny | Allow | Allow | Interactive entity relationship graph |
| 10 | Creator Discovery | `/creators` | Allow | Deny | Allow | Allow | Multi-facet creator search & filter |
| 11 | Creator Profile | `/creators/:id` | Allow | Allow | Allow | Allow | Public profile & Creator Time Machine |
| 12 | Connect Social Accounts | `/connect-accounts` | Allow | Allow | Allow | Deny | OAuth connection cards & revoke controls |
| 13 | Creator Data Passport | `/creators/:id/passport` | Allow (Consented) | Allow (Own) | Allow (Consented) | Allow | Private analytics hidden without active creator consent |
| 14 | Creator Marketplace | `/marketplace` | Deny | Allow | Allow | Allow | Lists TrustGate-verified product campaigns only |
| 15 | Product Submission | `/products/submit` | Allow | Deny | Allow | Allow | Submit product specs, claims, docs & sample info |
| 16 | Product Verification Center | `/trustgate/review` | Read-Only (Own) | Deny | Full Review | Full Review | Provisioned staff only. No review of own submissions or organization |
| 17 | Product Trust Passport | `/products/:id/trust-passport` | Allow | Allow | Allow | Allow | Itemized checks & limitations (no single composite score) |
| 18 | Product & Creator Testing | `/product-testing` | Allow | Allow | Allow | Allow | Sample tracking & Creator Truth Reviews (non-paid) |
| 19 | Campaign Studio | `/campaigns/new` | Allow | Deny | Allow | Allow | Requires TrustGate-verified product |
| 20 | AI Matching & Spending Planner | `/campaigns/:id/planner` | Allow | Deny | Allow | Allow | OR-Tools ILP planner + mandatory human approval gate |
| 21 | Campaign Execution & Monitoring | `/campaigns/:id/monitor` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own deliverables/links |
| 22 | Campaign Attribution & Final Report | `/campaigns/:id/report` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own attribution metrics |
| 23 | AI Command Center | `/ai-command-center` | Allow | Deny | Allow | Allow | 6-agent telemetry & benchmark evaluation reports |
| 24 | Admin & Data Operations | `/admin/operations` | Deny | Deny | Deny | Allow | Strict Admin-only operational console |
| 25 | Settings (12 Sections) | `/settings` | Allow (Brand) | Allow (Creator) | Allow (Agency) | Allow (Admin) | Role-adaptive sections (e.g., Team & Access for Brand/Agency only) |

</details>

### Governance boundaries

- **Identity.** [Authentication](backend/README.md) uses Argon2id, short-lived JWTs, rotating refresh tokens, revocable sessions and optional TOTP. Public registration rejects `ADMIN`. Provision administrators through the internal CLI.
- **Privacy.** [Social Connect](docs/SOCIAL_CONNECT.md) protects OAuth tokens with AES-256-GCM. Creators can grant and revoke analytics and audience access separately. A revoked grant removes the corresponding private fields from subsequent responses.
- **Provenance.** `data_source_type` separates `DEMO_SEED`, `BENCHMARK_CSV` and `OAUTH_VERIFIED`. Agent reads require sign-in. Official benchmark access requires an admin. A fresh checkout has no model snapshots. Live matching requires consented applicants and a [trusted model publisher](docs/CAMPAIGNS.md).
- **Human decisions.** The TrustGate assistant performs rule-based prechecks. An independent admin or provisioned verification officer records final decisions. Document checks cannot guarantee physical safety. Only the owning brand can approve and activate its campaign.
- **Copilot.** When configured, a submitted question sends the conversation context and a server-selected page summary to Groq. Keep private information out of prompts. Model text is advisory and can be inaccurate.

## Full Local Setup (Optional)

Skip this section for results reproduction. The app uses the root [.env.example](.env.example) for local infrastructure and auth. Optional overrides can be copied once from the [backend](backend/.env.example) and [frontend](frontend/.env.example) templates. Leave private keys blank unless you enable the corresponding integration. All Vite settings are public.

```powershell
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (-not (Test-Path frontend/.env)) { Copy-Item frontend/.env.example frontend/.env }
```

Run these commands in PowerShell from the repository root. Use **Python 3.11+**, **Docker Desktop** with Linux containers and Docker Compose v2. For frontend development use **Node.js 20.19+, 22.12+ or 24+** with npm. The [local setup notes](PROJECT_STATUS.md#local-setup) cover host configuration.

### Option A · Docker Compose (recommended)

The [setup script](scripts/setup/init_env.py) copies [.env.example](.env.example) into an ignored `.env`, replacing the database, JWT and encryption placeholders with fresh secrets. It preserves an existing file. Keep the original secrets when reusing existing volumes.

```powershell
python scripts/setup/init_env.py
docker compose up -d --wait postgres redis
docker compose build backend workers frontend
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up --build -d --wait
docker compose exec backend alembic -c backend/alembic.ini check
docker compose exec workers arq workers.main.WorkerSettings --check
curl.exe -fsS http://127.0.0.1:5173/api/v1/health
```

| Open | What to check |
| --- | --- |
| [Landing page](http://127.0.0.1:5173/) · [Sign in](http://127.0.0.1:5173/login) | Use the same host throughout the session. |
| [Status](http://127.0.0.1:5173/status) · [API health](http://127.0.0.1:8000/api/v1/health) | Confirm PostgreSQL and Redis respond. Host ports are 15432 and 6379. |
| [FastAPI docs](http://127.0.0.1:8000/docs) | Inspect request schemas and authentication requirements. |

A fresh clone has no model snapshots. Use the [benchmark steps](#rebuild-the-synthetic-benchmark) for demo forecasts. Use `docker compose logs -f` for diagnostics and `docker compose down` to stop containers while keeping volumes.

<details>
<summary><strong>Optional setup · admin, Copilot, social providers and Neo4j</strong></summary>

- **Admin** · Run `docker compose exec backend python -m backend.scripts.create_admin` in a private terminal. See the [authentication guide](backend/README.md).
- **Copilot** · Configure `GROQ_API_KEY` privately in the ignored `backend/.env`. The default `GROQ_MODEL` is `openai/gpt-oss-20b`. Recreate the API with `docker compose up -d --force-recreate backend`. Keep provider credentials out of browser code.
- **OAuth** · Follow [Social Connect](docs/SOCIAL_CONNECT.md) for provider registration, callback URLs, scopes and feature flags. Core local setup works without provider keys.
- **Graph** · Run `docker compose --profile graph up -d --wait neo4j`. To use it in the standard stack, set `GRAPH_BACKEND=neo4j` in the root `.env` and recreate the services with `docker compose up -d --force-recreate backend workers`. See [graph configuration](docs/INTELLIGENCE.md) and [Neo4j Browser](http://127.0.0.1:7474).

</details>

### Option B · Local development

Use Docker for the databases and run the application on the host. The stop command frees the application ports and avoids running two sets of scheduled jobs. `npm ci` installs the versions pinned in [package-lock.json](frontend/package-lock.json).

```powershell
python scripts/setup/init_env.py
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
npm.cmd ci --prefix frontend
docker compose stop frontend workers backend
docker compose up -d --wait postgres redis
alembic -c backend/alembic.ini upgrade head
```

Open three terminals in the repository root. Activate `.\.venv\Scripts\Activate.ps1` in both Python terminals.

| Terminal | Command |
| --- | --- |
| API | `python -m uvicorn backend.app.main:app --reload` |
| Worker | `arq workers.main.WorkerSettings` |
| Web | `npm.cmd --prefix frontend run dev -- --host 127.0.0.1` |

### Rehearse with four demo accounts

Use the activated Python environment from Option B with PostgreSQL and Redis running. Stop any host API, worker and Vite processes first. The [seed script](backend/scripts/seed_demo_accounts.py) migrates a separate `spend_it_right_demo` database. The [demo overlay](docker-compose.demo.yml) switches the application to that database, Redis database 14 and PostgreSQL graph storage.

> [!CAUTION]
> Run the seed command in a private terminal before screen sharing. It displays the shared password, rotates it by default and revokes old demo sessions. Keep the password out of Git, screenshots and logs.

```powershell
python -m backend.scripts.seed_demo_accounts --show-password
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --build --wait
```

Sign in as Brand, Creator, Agency or Admin. Look for **Demo Seed**. The fixture includes a Gaming Headset campaign draft. Its sample product status provides no real verification or certification. For the complete planning and attribution scenario run the [headset test](tests/backend/test_headset.py).

- **Restart** the seeded demo with `.\Start-Demo.cmd`.
- **Reset and verify** all four logins with `python -m backend.scripts.seed_demo_accounts --verify --show-password` while the overlay is running. This changes the generated password again.
- **Return** to the standard migrated database with `docker compose up -d --wait`.

### Run the tests

The badges report a local run with PostgreSQL, Redis and Neo4j enabled. Use the Option B environment in a separate terminal. Keep the API and Vite running on ports 8000 and 5173 for the two browser integration checks. Python integration tests create temporary databases and require local database creation privileges. Use local services only.

```powershell
docker compose up -d --wait postgres redis
docker compose --profile graph up -d --wait neo4j
$env:RUN_INTEGRATION = "1"
$env:RUN_NEO4J = "1"
python -m pytest -q --tb=short
curl.exe -fsS http://127.0.0.1:5173/api/v1/health
cd frontend
npm.cmd run test
npx.cmd --no-install tsc --noEmit
npm.cmd run build
cd ..
```

| Check | Recorded result |
| --- | --- |
| Python · backend, workers and ML | **179 passed**, zero skips |
| Vitest · 15 files | **84 passed** |
| TypeScript · Vite production build | **Both passed** |

For just the campaign walkthrough, run `python -m pytest -v tests/backend/test_headset.py` with integration enabled. See [project status](PROJECT_STATUS.md) for verification history and the [CI workflow](.github/workflows/bootstrap.yml) for automated checks.

### Validation and staging checks

Run from the repository root in the activated Python environment. The delivery check requires local PostgreSQL with database creation privileges, Redis and a configured root `.env`. It creates and removes its own database and uses temporary signing keys and a loopback FastAPI server. No production or demo account is needed.

```powershell
python ml_engine/scripts/evaluate_validation_suite.py
python backend/scripts/check_oauth_readiness.py
python backend/scripts/validate_staging_delivery.py
```

The [validation diagnostics](docs/VALIDATION_DIAGNOSTICS.md) and [JSON results](docs/VALIDATION_DIAGNOSTICS.json) use a separate TF-IDF/SVD run. The default source is `SYNTHETIC_VALIDATION`. Training uses TRAIN and the last four weeks of TUNING are reserved for evaluation. FINAL_TEST stays sealed. The command replaces both reports, so preserve the synthetic baseline before running with an official CSV. Review the report before publishing benchmark results.

- **Coverage.** Global to tier-specific calibration moved Nano from 85.88% to 84.71% and Mid from 69.89% to 73.12%. Mid remained below target. The validation slice had no Macro observations.
- **Integrity.** The original threshold caught 38 of 48 spikes. Increasing it improved overall F1 but missed one additional spike. The published threshold remains unchanged.
- **Allocation.** All five hard constraints passed at each of three budgets. Relative regret ranged from 61.10% to 85.37%. The hindsight solver knows future posting availability.
- **Delivery.** A staging-only publisher checks the manifest and three CatBoost files before admin promotion. Two HTTP predictions matched the trained version. A signed UTM and promo-code purchase counted once. A repeat was idempotent. Revenue changes do not change view-based regret. Production still needs a trusted artifact source and a merchant sender.
- **Social connections.** The read-only check uses temporary credentials to exercise authorization URLs and cookie-bound, one-use state for YouTube, Instagram and TikTok. It verifies YouTube S256 PKCE and the AES-256-GCM vault. Instagram and TikTok use state without PKCE in these adapters. Register callbacks and supply approved credentials as described in [Social Connect](docs/SOCIAL_CONNECT.md) before live testing.

### Rebuild the synthetic benchmark

Start from the root with the Python environment active. The MiniLM path needs the transformer dependencies and access to the model on first use. The four commands share the same dataset and output root. They write local demo artifacts, so preserve any earlier run you need before rebuilding.

```powershell
python -m pip install -r ml_engine/requirements-transformers.txt
python -m ml_engine.data.synthetic_benchmark
python -m ml_engine.data.ingest validate --demo data/synthetic/demo_seed.csv
python -m ml_engine.agents.trend_scout data/synthetic/demo_seed.csv --demo
python -m ml_engine.agents.influencer_intel data/synthetic/demo_seed.csv --demo
python -m ml_engine.agents.campaign_auditor data/synthetic/demo_seed.csv --demo
python -m ml_engine.planner.tune_weights data/synthetic/demo_seed.csv --demo
python -m scripts.audit_demo .
```

- For a lighter CPU run, skip the transformer installation and add `--tfidf` to the Trend Scout command. Treat the resulting numbers as a separate run.
- For official data, follow the [benchmark guide](docs/BENCHMARKS.md). Validate with `python -m ml_engine.data.ingest validate data/raw/competition.csv`. Keep the official CSV outside Git and never apply `--demo` to it.
- Sign in before reading [top trends](http://127.0.0.1:8000/api/v1/agents/trend-scout/trends/top), [interval coverage](http://127.0.0.1:8000/api/v1/agents/influencer-intel/evaluation) or [auditor results](http://127.0.0.1:8000/api/v1/agents/campaign-auditor/evaluation). For direct API calls send a bearer token. Official reports require an admin.

## Repository Structure

```text
.
|-- backend/
|   |-- app/
|   |   |-- api/           HTTP routes and request handling
|   |   |-- core/          Settings, authentication and screen permissions
|   |   |-- connectors/    Social provider adapters
|   |   |-- graph/         PostgreSQL and Neo4j repositories
|   |   `-- services/      Campaigns, TrustGate, analytics and Copilot
|   |-- migrations/        Alembic revisions
|   `-- scripts/           Admin and isolated demo provisioning
|-- ml_engine/
|   |-- data/              Validation, temporal splits and synthetic data
|   |-- agents/            Trend Scout, Influencer Intel and Campaign Auditor
|   |-- planner/           Pricing, optimization, tuning and explanations
|   `-- counterfactual/    Alternate allocations and hindsight comparisons
|-- workers/
|   |-- main.py            ARQ settings and schedules
|   `-- tasks/             Social sync and intelligence cycle
|-- frontend/
|   |-- src/               React application and design system
|   `-- tests/             Vitest suites
|-- docs/
|   `-- assets/            Banner and screenshot gallery
|-- data/                  Data provenance and local-only dataset folders
|-- results/               Synthetic predictions and reference metrics
|-- scripts/               Reproduction, environment setup and benchmark audit
`-- tests/                 Backend integration and ML tests
```

### Tech stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Browser | React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query | Role-aware screens, navigation and server state |
| Visualizations | Recharts, D3 Sankey, Cytoscape.js | Forecast intervals, budget flows and graph exploration |
| API | Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Validated requests, access checks and schema migrations |
| Data and jobs | PostgreSQL 16, pgvector, Redis 7, ARQ, optional Neo4j 5 | Transactional state, scheduled work and relationships |
| Modeling | Sentence-Transformers, scikit-learn, statsmodels, CatBoost | Topic discovery, forecasting, calibration and history checks |
| Decisions | Google OR-Tools CP-SAT | Constrained plans and counterfactual allocations |
| Assistant | Groq, server-sent events | Stream explanations of authorized page context |

## Roadmap

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the implementation record, open issues and release checks.

- [x] Build the four-role platform, temporal pipeline, three agents and constrained planner.
- [x] Connect TrustGate, creator permissions, campaign tracking and counterfactual reports across 25 screens.
- [x] Exercise the synthetic benchmark and isolated Gaming Headset workflow.
- [x] Investigate subgroup coverage, spike recall and counterfactual regret on [held-out validation data](docs/VALIDATION_DIAGNOSTICS.md).
- [ ] Evaluate the official competition CSV when supplied. Run `python ml_engine/scripts/evaluate_validation_suite.py --csv data/raw/competition.csv`.
- [x] Verify OAuth authorization URLs, YouTube PKCE, state CSRF guards and AES-256 token vault encryption in [staging preflight](backend/scripts/check_oauth_readiness.py).
- [ ] Complete external Meta, YouTube and TikTok app review with approved production credentials.
- [x] Validate trusted live model publication and signed merchant conversion delivery in staging with the [loopback runner](backend/scripts/validate_staging_delivery.py) and [integration tests](tests/backend/test_staging_delivery.py).

## Contributing

Start with the [architecture decisions](docs/ARCHITECTURE_DECISIONS.md), [API conventions](docs/API_CONVENTIONS.md) and [frontend guide](docs/FRONTEND.md). Keep changes focused. Include regression tests and identify the data source behind any screenshots or evaluation claims. For permission changes, update the [matrix](docs/RBAC_MATRIX.md), regenerate the screen definitions with `python -m backend.app.core.screens` and test both direct URL access and backend ownership.

```powershell
ruff check .
ruff format --check .
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run format:check
```

Run the [test suite](#run-the-tests) before submitting changes. Leave credentials, datasets, model binaries and build output outside Git.

## Team & Contributors

- **Arnav Raut** (`@itsarnxv`) — Architecture, ML Pipeline & Cloud Deployment
- **Ayush Kale** (`@ayushkale355-debug`) — Collaborator, Documentation & QA Verification

---

<div align="center">
  <strong>SPEND IT RIGHT.</strong><br />
  <sub>License · License file is included. Ask the repository owner for permission before redistribution.</sub>
  <p><a href="#top">Back to Top ↑</a></p>
</div>

# Spend It Right

**Technical project report · 30 December 2026**

Campaign forecasting, allocation and independent product review

Evidence base · [Engineering record](../PROJECT_STATUS.md) · [System guide](../README.md) · [Validation data](VALIDATION_DIAGNOSTICS.json) · [Permissions](RBAC_MATRIX.md)

## 1. Executive brief

A brand can buy a creator’s next post. It cannot buy the average of that creator’s last ten posts. That distinction matters when a single exceptional video drives the asking price, a product claim lacks evidence, or a dashboard credits a purchase nobody tracked.

We built Spend It Right to put those decisions on a common record. A React client calls FastAPI services backed by PostgreSQL. A separate graph projection connects creators, content and campaigns. Trend Scout forecasts four weeks of topic volume. Influencer Intel estimates the next result and an 80% prediction interval. Campaign Auditor flags changes in posting history. An OR-Tools integer program allocates the budget. The owning brand must approve the result. A separate reviewer decides which product claims the evidence supports.

In loopback staging, an administrator promoted a checksummed model and reproduced two predictions. Replaying a signed ₹1,234.56 purchase left exactly one sale on the ledger. The harder result came from synthetic validation. All 15 allocation checks passed, yet the ₹10,00,000 plan trailed a hindsight oracle by 61.10%. We can defend the spending limits. We still need the official competition data to judge how well the recommendations travel.

## 2. Where a campaign can go wrong

### 2.1 A point estimate hides the downside

Consider the Gaming Headset rehearsal. The model put Mira’s next post at 31,547 views, with bounds of 28,709 and 32,826. A buyer working from the middle number alone cannot tell how much performance is at risk. We show the interval alongside the price and keep the original estimate for comparison after publication. These numbers come from a [synthetic creator history](../PROJECT_STATUS.md#demo-showcase-and-recording-reset).

### 2.2 A sudden jump has several explanations

An inorganic burst and a genuinely successful release can both produce a steep jump. A creator can also leave a long gap in the record or switch subjects while their older work still dominates the average. We give the reviewer dates, changes in magnitude and evidence of a shift in subject. None of those observations establishes intent.

### 2.3 A seller has a stake in the answer

A brand knows its product well enough to supply the specifications. It also stands to gain from approval. If the same person can create a second public account with review privileges, a different login offers little protection. We closed public officer registration and check each reviewer’s relationship to the submission again at decision time.

### 2.4 A click is easy to count twice

A merchant can retry a successful purchase callback after losing the response. A model might independently associate the same sale with a campaign. The first problem calls for a stable event identifier. The second calls for separate reporting. Even a correctly attributed promo code cannot tell us whether the buyer would have purchased anyway.

## 3. System architecture and data boundaries

### 3.1 Who can write what

We keep the approval, the purchased placements and the merchant’s event ledger in PostgreSQL. A request can lock a record, test the current approval and commit the change in one transaction. The graph serves a different question. Starting at a brand, which creators, campaigns and posts share a topic, and what evidence connects them?

```mermaid
flowchart TB
    subgraph Outside["Outside the application"]
        Browser["React · TypeScript · Vite"]
        Social["Authorized social providers"]
        Public["Public ad libraries and feeds"]
        Merchant["Merchant checkout"]
    end
    subgraph App["Application boundary"]
        API["FastAPI · session, role and object checks"]
        Hook["Signed conversion handler"]
        Jobs["ARQ workers · social sync and intelligence cycle"]
        ML["ML engine · Trend Scout, Influencer Intel, Campaign Auditor"]
        Solve["OR-Tools CP-SAT"]
        Cache[("Redis")]
        SQL[("PostgreSQL · records and approvals")]
        Graph[("Neo4j · graph projection")]
    end
    Browser -->|application requests| API
    Social -->|OAuth callback| API
    Social -->|authorized observations| Jobs
    Public -->|public ads| Jobs
    Public -->|YouTube feed| Demo["Isolated showcase reader"]
    Demo --> DemoDB[("Demo database")]
    Merchant -->|HMAC and timestamp| Hook
    Hook --> SQL
    API <--> SQL
    API <--> Cache
    Cache --> Jobs
    Jobs <--> SQL
    Jobs --> Graph
    API --> Graph
    ML -->|versioned signals| API
    API -->|eligible candidates| Solve
    Solve -->|proposal| API
```

The [React route guard](../frontend/src/app/navigation/RoleGuard.tsx) reads a generated copy of the permissions matrix. For protected object routes it asks the server about the specific record before mounting the view. The API checks access on its own requests too. Hiding a menu item cannot protect an endpoint.

We use [Redis and the workers](../workers/tasks/intelligence_cycle.py) to keep collection off the interactive request path. The cycle observes inputs, extracts relationships, stores observations, compares activity, checks predictions against outcomes and recommends follow-up. A failed connector can leave a partial run. Public ad records expose the creative and observation dates. The feed supplies no basis for reporting an advertiser’s private spend, impressions or sales.

### 3.2 A graph can be rebuilt

The [graph repository](../backend/app/graph/) supports a PostgreSQL edge store for a small installation and a separate Neo4j namespace for graph queries. As the [worker notes](INTELLIGENCE.md) explain, each cycle rebuilds the authorized projection and prunes stale links. A Neo4j commit can succeed before a later PostgreSQL step fails. Until the next successful refresh, a graph query may therefore run ahead of the ledger. We keep purchase totals on the ledger and avoid switching graph stores silently during an outage.

The [showcase run](../PROJECT_STATUS.md#demo-showcase-and-recording-reset) recorded 77 nodes and 299 edges in each store. The Brand view derived an additional conversion node and edge. Counting items on that screen would give a different answer from counting persisted relationships.

Direction matters when we trace a campaign. A [`RIPPLED_FROM` edge](../backend/app/services/ripple_detector.py) points from a responding post back to its predecessor. We look for a submitted parent, a mention, a tracked link or a campaign hashtag. The 14-day window starts at the original post. A reply near the end of that window cannot keep a chain alive indefinitely, and its existence says nothing about whether a customer bought the product.

### 3.3 A source label changes the read path

[Database selection](../backend/app/database.py) binds ordinary API sessions to `OAUTH_VERIFIED` unless the database is `spend_it_right_demo`. There the session uses `DEMO_SEED`. [SQLAlchemy session rules](../backend/app/models/scoping.py) filter post reads, including aliases, and reject a change of source on an existing post. A browser parameter cannot turn a seeded post into an authorized observation.

The [benchmark reader](../backend/app/services/benchmarks.py) handles `BENCHMARK_CSV` separately. The offline label `SYNTHETIC_VALIDATION` identifies a diagnostic run on generated data. It grants no rights to a creator’s account. A rehearsal can exercise the approval checklist while live activation stays blocked.

## 4. Forecasting, history checks and allocation

### 4.1 The clock comes first

We [validate the CSV](../ml_engine/data/ingest.py) after deduplicating creator, publication date and caption. Admission requires at least 300 creators, 40 posts per creator, 12,000 unique posts and 12 calendar months. Let `T` be the latest publication in the dataset. The [splitter](../ml_engine/data/splits.py) fixes the time boundaries once.

| Partition | Publication window | Permitted work |
|---|---|---|
| `TRAIN` | Before T − 112 days | Fit transforms, topics and estimators |
| `TUNING` | From T − 112 days up to T − 56 days, end excluded | Calibrate, choose weights and run time-ordered diagnostics |
| `FINAL_TEST` | From T − 56 days through T, both included | Score frozen choices |

`SplitGuard` rejects held-out rows in a training context. That still leaves a subtler leak. Two posts can have the same timestamp. The [feature builder](../ml_engine/agents/influencer_intel/features.py) computes the entire group before adding any of its outcomes to creator histories or tier medians. Sorting by date alone would let the second row see the first.

### 4.2 Trend Scout counts posts against a fixed vocabulary

If we clustered captions anew every week, a rising count could reflect a moving cluster boundary. We [embed training captions](../ml_engine/agents/trend_scout/topics.py) with `all-MiniLM-L6-v2`, fit 60 K-means centroids and label them with class-based TF-IDF. After freezing the mapping, we assign later captions to the existing topics. The CPU diagnostics fit a separate TF-IDF/SVD mapping in a temporary directory.

At each forecast origin, the [weekly counter](../ml_engine/agents/trend_scout/forecaster.py) includes the left edge of each bin and excludes the right. A topic needs at least ten posts in the preceding eight weeks. We compare ARIMA(1,0,0), damped Holt and an eight-week moving average. Each returns four weekly counts with 80% bands. Given their sum `F` and the preceding four-week count `P`, the ranking uses `(F − P) / max(P, 1)`. We also show the absolute change. A small denominator can make an ordinary increase look spectacular.

The [showcase importer](../backend/scripts/seed_demo_showcase.py) reads public YouTube RSS feeds in Atom format. It checks the channel ID, video ID and publication time and rejects future entries. Missing views stay missing. The [recorded refresh](../PROJECT_STATUS.md#demo-showcase-and-recording-reset) returned 60 videos from four of five channels and ten title matches. We display those snapshots beside the frozen forecasts without retraining the model.

### 4.3 Influencer Intel estimates a range around the creator’s own baseline

For a post at time `t` we use the median of up to ten strictly earlier results as `u`. With no history we look for an earlier training median in the same follower tier, then the earlier global training median, then zero. The [CatBoost models](../ml_engine/agents/influencer_intel/model.py) estimate quantiles 0.10, 0.50 and 0.90 of the log ratio

$$
y = \log\left(\frac{\mathrm{result}+1}{u+1}\right).
$$

The history-only model can run before a creator has drafted anything. We give it the first, third, fifth and tenth lags, recent dispersion, posting frequency and a four-week slope in log performance. Without a scheduled date, we anchor that slope at the last observation. A separate variant accepts caption and schedule features.

We keep the median fixed if the quantiles cross. For conformalized quantile regression (CQR), each calibration observation contributes the larger of the two signed errors, `max(q10 − y, y − q90)`. With `n` observations we take the score at ascending rank `ceil((n + 1) × 0.80)`. We subtract that adjustment from the lower quantile and add it to the upper one, keeping the median inside. Each adjusted value `a` returns to the original scale as `max(0, exp(a) × (u + 1) − 1)`.

**SYNTHETIC_VALIDATION · History-only coverage.** The [tier diagnostic](VALIDATION_DIAGNOSTICS.md) compares one global correction against a separate correction within each group (Mondrian CQR). Groups with fewer than 20 calibration rows fall back to the global correction.

| Follower tier | Calibration posts | Evaluation posts | Global | Within tier |
|---|---:|---:|---:|---:|
| NANO | 91 | 85 | 85.88% | 84.71% |
| MICRO | 464 | 477 | 77.57% | 76.94% |
| MID | 278 | 279 | 69.89% | 73.12% |
| MACRO | 0 | 0 | No rows | No rows |
| MEGA | 278 | 275 | 78.55% | 79.64% |

Nano moved inside the 75–85% target band. Mid still missed it. Micro moved farther from 80%, and Macro supplied no evidence either way. Splitting by topic can be worse still. For “care / plant / pet”, coverage fell from 69.23% to 53.85% on 26 evaluation posts. We would hesitate to make that adjustment the default. Summing individual bounds also gives no guarantee of 80% coverage for a campaign total.

### 4.4 Campaign Auditor looks for three kinds of change

The [spike detector](../ml_engine/agents/campaign_auditor/detectors.py) compares log performance and log performance per follower with trailing medians. It needs at least five earlier posts and looks back at most ten. Median absolute deviation sets the scale. Isolation Forest and Local Outlier Factor measure novelty, but an unusually low result must not trigger an upward spike. A magnitude check handles that case. A second unusually high result within 14 days adds evidence.

For gaps, we measure how far the longest interval exceeds the usual cadence and how much of the whole timeline it spans. For drift we compute cosine distance between the mean embedding of the last five captions and the earlier centroid, then Jensen–Shannon divergence between the two topic distributions. A logistic calibration maps the strongest signal to trust risk. We check the campaign brief separately. An otherwise regular history can still violate a brand’s explicit exclusion.

The [alteration code](../ml_engine/agents/campaign_auditor/benchmark.py) multiplies results in a contiguous 14-day interval by five, removes a contiguous third of elapsed time, or replaces the last five posts with unrelated content. Deleting a third of the rows would be a different experiment for an irregular publisher.

**SYNTHETIC_VALIDATION · Paired histories.** Each alteration has 48 held-out originals and their altered copies. A disjoint group proposed the candidate threshold. The baseline here is the existing Auditor threshold, distinct from the Largest Jump comparator in Section 7.

| Alteration | Threshold | Precision | Recall | F1 | False positive rate |
|---|---:|---:|---:|---:|---:|
| `5x_spike` | 0.5361 | 92.68% | 79.17% | 85.39% | 6.25% |
| `deleted_gap` | 0.5361 | 94.12% | 100.00% | 96.97% | 6.25% |
| `topic_drift` | 0.5361 | 94.12% | 100.00% | 96.97% | 6.25% |
| Combined | 0.5361 | 93.71% | 93.06% | 93.38% | 6.25% |
| `5x_spike` | 0.6003 | 94.87% | 77.08% | 85.06% | 4.17% |
| `deleted_gap` | 0.6003 | 96.00% | 100.00% | 97.96% | 4.17% |
| `topic_drift` | 0.6003 | 96.00% | 100.00% | 97.96% | 4.17% |
| Combined | 0.6003 | 95.68% | 92.36% | 93.99% | 4.17% |

We kept the existing threshold. The candidate improved combined F1 and reduced false positives, but spike recall fell to 77.08%. At the original threshold, nine missed spikes affected two posts and one affected a single post. A fortnight is short for a creator who publishes infrequently.

In the separate `DEMO_SEED` rehearsal, Kabir Arena triggered a spike flag. Zoya Tech triggered a gap and a recent topic shift. Both stayed out of the two recommended plans. These are fictional cases for inspecting the evidence a reviewer sees.

### 4.5 Spending Planner turns predictions into a feasible order

When a brand cuts a budget, asking a language model to divide the remaining rupees gives us no certificate of feasibility or optimality. We need both on every recalculation. We use [OR-Tools CP-SAT](../ml_engine/planner/optimizer.py). The [Copilot](../backend/app/services/copilot_service.py) can explain a saved recommendation. It cannot assign rupees or change the solver’s inputs.

Each binary variable `xᵢₖ` buys creator `i`’s post `k`. The first purchase selects the creator (`zᵢ`). Let `E` be the median estimate, multiplied by brief fit only for `BRIEF_ALIGNED`. Let `H` and `L` be the upper and lower estimates, `R` the trust risk and `G` the topic growth. With marginal factors `d = (1.00, 0.85, 0.70)` we maximize

$$
\sum_i\sum_{k=1}^3 x_{ik}d_k
\left(E_i-\lambda\frac{H_i-L_i}{2}-\mu R_i+\gamma G_i\right).
$$

We remove explicit avoid-list conflicts, critical blocks, risk at or above 0.70, missing rates and first posts over the creator cap before solving. The [pricing module](../ml_engine/planner/pricing.py) uses the fixed competition schedule or an explicit marketplace rate. Calling someone “Micro” in the coverage table does not set their price. The Micro calibration tier includes creators with 10,000 to fewer than 100,000 followers. The competition rate jumps from ₹12,000 to ₹40,000 at 50,000 followers.

| Hard constraint | What the solver enforces |
|---|---|
| Ordered posts | `xᵢ₃ ≤ xᵢ₂ ≤ xᵢ₁ = zᵢ`, at most three purchases |
| Distinct creators | `Σ zᵢ ≥ target`, with a minimum target of four |
| Mega creators | At most two selected creators with at least 1,000,000 followers |
| Creator spend | `priceᵢ × Σₖ xᵢₖ ≤ ₹3,50,000` for each creator |
| Campaign spend | `Σᵢ priceᵢ × Σₖ xᵢₖ ≤ budget`, with reserve allowed |

We compute the minimum feasible spend by trying zero, one and two mega creators and taking the cheapest eligible first posts in each group. If no combination reaches the required headcount, extra money alone cannot fix it. CP-SAT rounds scaled utility coefficients to integers while preserving whole rupees exactly. The solver requires an optimal result within one second for a proposal or five seconds for hindsight. A timeout is a failure to prove optimality.

The [weight search](../ml_engine/planner/tune_weights.py) minimizes mean relative regret and breaks ties on mean return per rupee. In this diagnostic the first fortnight of early `TUNING` calibrated the replay for the second. We then recalibrated on both fortnights before evaluating the later window. The recorded [winning weights](VALIDATION_DIAGNOSTICS.json) were `risk = 0.0`, `trust = 4445.461572426834` and `growth = 0.0`. Here the interval and growth informed the reviewer but contributed no direct marginal reward. Changing a coefficient to make every signal appear influential would misrepresent the run.

### 4.6 Regret and human sign-off

We score the chosen and hindsight allocations on the same realized outcomes, with the same decay and caps. If `O` is the oracle outcome and `A` the chosen outcome, regret is `(O − A) / O`. The [validation runner](../ml_engine/scripts/evaluate_validation_suite.py) returns no ratio when the denominator is zero.

**SYNTHETIC_VALIDATION · Offline replay.** Outcome columns are performance units, not rupees. Only the oracle sees the later results when choosing creators.

| Budget INR | Spent INR | Creators | Checks | Chosen outcome | Oracle | Regret |
|---:|---:|---:|---:|---:|---:|---:|
| 200,000 | 200,000 | 5 | 5/5 | 156,150.00 | 1,066,995.00 | 85.37% |
| 600,000 | 600,000 | 15 | 5/5 | 436,039.00 | 1,553,554.55 | 71.93% |
| 1,000,000 | 1,000,000 | 24 | 5/5 | 749,464.25 | 1,926,828.35 | 61.10% |

In this offline experiment we take each creator’s first three later results. A purchased slot with no corresponding post scores zero. The oracle knows in advance who will publish and can buy around missing slots. This replay penalizes availability errors alongside forecast errors. We cannot read the gap as recoverable sales.

The [campaign counterfactual engine](../ml_engine/counterfactual/engine.py) handles actual campaigns differently. It removes a creator and solves again against the frozen pool for an exclusion scenario. For hindsight, a missing observation in any feasible slot produces `INSUFFICIENT_HISTORY`. We refuse to guess how an unobserved placement performed. Recorded outcomes already reflect fatigue, so the engine applies no second discount.

The [campaign workflow](CAMPAIGNS.md) makes recalculation cheap and approval deliberate. The separate `DEMO_SEED` headset preview allocated ₹9,98,000 across ten creators. At ₹6,00,000 it allocated ₹5,99,000 across eight. The [planner screen](../frontend/src/modules/campaigns/Planner.tsx) asks the brand to review and confirm the proposal. The server rejects a stale revision.

```mermaid
flowchart LR
    A["Verified product and brief"] --> B["Preview allocation"]
    B --> C{"Reviewed revision still current?"}
    C -->|Changed · HTTP 409| B
    C -->|Yes| D["Save plan and submit"]
    D --> E["Owning brand confirms"]
    E --> F["Immutable approval"]
    F --> G{"Activation checks pass?"}
    G -->|No| H["Keep execution blocked"]
    G -->|Yes| I["Create deliverables, links and codes"]
```

The [campaign routes](../backend/app/api/v1/campaigns/routes.py) separate approval from activation. Before activation we recheck product verification, creator access, partner standing, campaign dates and the HTTPS destination. The operation creates work assignments. It transfers no money.

## 5. TrustGate, editorial independence and security

### 5.1 Why we changed who can register

Our earlier role model allowed an agency to join publicly. Once an officer could approve a product, leaving that route open would let a seller acquire review authority through signup. [Registration](../backend/app/main.py) now returns HTTP 403 for `AGENCY` and `ADMIN` at `POST /api/v1/auth/register`. A brand (`BRAND`) or creator (`INFLUENCER`) can still sign up. An administrator provisions an internal verification and campaign officer through Screen 24. The ordinary role editor cannot promote someone into either internal role.

Existing agency accounts keep delegated client work. Review authority additionally requires an active administrator or an active officer with `provisioned_at` set. The [review service](../backend/app/services/trustgate.py) rejects the submitter, owning brand, accepted members of that brand’s team and anyone who uploaded the product’s evidence. This applies even to an administrator. The same conflict matters for private downloads and requests for missing information. [Migration 011](../backend/migrations/versions/011_internal_verifiers.py) recovers prior submitters from submission events and enforces review restrictions in PostgreSQL.

### 5.2 What a product passport certifies

A business registration can establish who sold a headset. It says nothing about whether the microphone met a physical test. Averaging those checks into a single score would let paperwork hide a missing experiment.

| TrustGate check | Question the reviewer must answer |
|---|---|
| Brand identity | Who is accountable for the product? |
| Product documentation | Which item and specifications do the documents cover? |
| Claim evidence | Which advertised statements have supporting references? |
| Certification | Does the supplied certificate cover this product? |
| Review pattern | Which patterns warrant follow-up? |
| Public reputation | What independent public evidence is available? |
| Independent testing | Was physical testing completed and documented? |

The pre-check can identify missing documents. A human must enter the final decision from `HUMAN_REVIEW`. Identity and product documentation must be verified, no check may remain failed or in review, and the next review date must be in the future. `VERIFIED_WITH_LIMITATIONS` can coexist with incomplete independent testing. The passport separates supported claims from unsupported ones and states the limitations. New append-only history entries preserve the actor, role at the time and timestamp. Earlier records keep their original metadata.

### 5.3 Receiving a sample is different from publishing an ad

The [review schema](../backend/app/models/trustgate.py) binds the sample, creator and product together. A creator can file a Truth Review after confirming receipt. A unique shipment reference prevents a second review, and PostgreSQL enforces `is_paid_promotion IS FALSE`. Paid posts follow the deliverable workflow, where the manager verifies the advertising disclosure. Recording a publication in the platform cannot publish it on the creator’s behalf.

The [Creator Data Passport](SOCIAL_CONNECT.md) separates `PRIVATE_ANALYTICS` from `AUDIENCE_DEMOGRAPHICS`. A brand can have access to performance history without access to audience segments. The [passport reader](../backend/app/services/creator_passport.py) checks the viewer and grant on each request. Revocation removes the protected fields from subsequent reads. Administrator status alone does not grant access. A provider may also withhold a demographic breakdown even when the creator consents.

### 5.4 Publication depends on a trusted digest

We exercised [model publication](../backend/scripts/staging_publication.py) on a loopback FastAPI instance. The producer hashes the native CatBoost files `q10.cbm`, `q50.cbm` and `q90.cbm` and pins the SHA-256 digest of their manifest. The loader checks that digest, the version, the `DEMO_SEED` source and each file’s bytes before loading the models. A checksum supplied alongside an untrusted replacement would prove little. The producer’s separate pin is what matters.

Only an administrator can promote the candidate. The handler commits a security audit row containing the actor, version, digest and `candidate` to `active` transition before making the model available. The active reference lives in memory. Restarting this staging process loses it.

### 5.5 What the merchant signed

At [`POST /api/v1/webhooks/conversions`](../backend/app/api/v1/tracking.py), we require a ten-digit `X-Timestamp` within 300 seconds of the server clock. We compute HMAC-SHA256 over the timestamp bytes, a literal period and the raw request body. We compare the hexadecimal result with `X-Signature` before parsing the JSON. Re-serializing a valid payload can change the bytes.

The merchant’s `event_id` serves as the replay key. We check the campaign window and any supplied UTM identifiers, then insert against a unique event key. On conflict we compare the link, event type, amount, occurrence time and attribution type. An identical retry succeeds without incrementing revenue. Conflicting reuse returns HTTP 409. Only a new `TRACKED_DIRECT` purchase increments the counters. [Campaign analytics](../backend/app/services/campaign_analytics.py) keeps `MODEL_ESTIMATED` outcomes separate.

For OAuth, the [token vault](../backend/app/core/security.py) uses AES-256-GCM with a fresh 12-byte nonce and authenticated context. That nonce belongs to encryption. It has no role in deduplicating a merchant retry.

## 6. Walking a campaign through four roles and 25 screens

Start with the brand’s product submission. Switch to an independent officer for the review, then to the creator for the sample. Return to the brand for the budget decision. The administrator can inspect the audit trail without stepping into the brand’s place. The [Gaming Headset test](../tests/backend/test_headset.py) exercises the campaign workflow in isolation.

The table follows the [screen matrix](RBAC_MATRIX.md) and its [generated routes](../frontend/src/app/navigation/screens.json). B means Brand, C means Creator, O means internal verification officer (`AGENCY`) and A means Admin. “All” refers to those four roles. Screen access still leaves ownership, delegation and consent checks in force.

| Screen | Route | Roles | Action or boundary |
|---|---|---|---|
| 01 | `/` | B C O | Explore the public landing page. Signed-in admins use their workspace. |
| 02 | `/login`, `/register` | All | Sign in. Only B and C can register. |
| 03 | `/onboarding/role` | B C | Choose the public account type. |
| 04 | `/onboarding/profile` | All | Complete the role-specific profile. |
| 05 | `/dashboard` | All | Inspect campaign activity or the creator’s own obligations. |
| 06 | `/intelligence` | All | Find the last sync and inspect a restricted source. |
| 07 | `/trends` | All | Compare observed weeks with the next four forecast weeks. |
| 08 | `/ad-intelligence` | B O A | Compare public creatives and observation dates. |
| 09 | `/knowledge-graph` | B O A | Expand a brand’s neighbors and inspect relationship evidence. |
| 10 | `/creators` | B O A | Filter candidates and compare public profiles. |
| 11 | `/creators/:id` | All | Inspect public content history and changes in niche. |
| 12 | `/connect-accounts` | B C O | Inspect provider scopes, sync or disconnect. |
| 13 | `/creators/:id/passport` | All | Creators manage their own grants. Other viewers see permitted fields. |
| 14 | `/marketplace` | C O A | Inspect eligible campaigns. Creators can apply or request a sample. |
| 15 | `/products/submit` | B O A | Submit specifications, claims and evidence for an authorized brand. |
| 16 | `/trustgate/review` | B O A | B follows its own case. Independent O or A can request evidence and decide. |
| 17 | `/products/:id/trust-passport` | All | Read the public checks, limitations and review date. |
| 18 | `/product-testing` | All | Track the shipment and compare unpaid reviews with paid posts. |
| 19 | `/campaigns/new` | B O A | Select a verified product and define the brief. |
| 20 | `/campaigns/:id/planner` | B O A | Recalculate and inspect rejections. Only the owning brand locks the plan. |
| 21 | `/campaigns/:id/monitor` | All | Check assigned links and disclosures. Creators see their own work. |
| 22 | `/campaigns/:id/report` | All | Reconcile permitted attribution totals. Officer access follows client delegation. |
| 23 | `/ai-command-center` | B O A | Inspect agent status, forecasts and evaluation reports. |
| 24 | `/admin/operations` | A | Provision an officer and inspect security events. |
| 25 | `/settings` | All | Revoke a session or update role-specific permissions. |

In the completed Winter rehearsal we recorded 441 simulated clicks, 33 simulated purchases, ₹1,15,467 in simulated revenue and nine ripple links. The collaboration finder initially returned no pairs. The audience fixtures overlapped too heavily, so we revised the synthetic distributions and kept the overlap threshold. The resulting 16 pairs demonstrate the interface on that fixture. They offer no estimate of real collaboration success.

## 7. Verification and measured results

### 7.1 Which run produced which number

These are recorded results from the [project log](../PROJECT_STATUS.md) and [officer verification record](../PROJECT_STATUS.md#internal-verification-officers--29-december-2026). The staging snapshot predates the officer changes. Adding the two test totals would count many of the same cases twice.

| Evidence | Recorded result | Scope |
|---|---|---|
| Staging validation, 29 December 2026 | 171 pytest passed, 78 Vitest passed in 15 files | PostgreSQL, Redis and Neo4j enabled |
| Application checks, 30 December 2026 | 175 pytest passed, 84 Vitest passed in 15 files | Integration enabled, including the officer changes |
| Frontend toolchain | TypeScript `tsc --noEmit`, ESLint, Prettier and Vite production build passed | [Build and check scripts](../frontend/package.json) |
| Python and database | Ruff lint and formatting, migration round trips and schema checks passed | Populated disposable database also rejected conflicted reviewers |
| [`evaluate_validation_suite.py`](../ml_engine/scripts/evaluate_validation_suite.py) | 15/15 plan constraints passed across three budgets | `SYNTHETIC_VALIDATION`, paired audit and CQR diagnostics in Section 4 |
| [`validate_staging_delivery.py`](../backend/scripts/validate_staging_delivery.py) | Three denied promotion roles, one audit row, two matching predictions, one recorded purchase | Loopback FastAPI, temporary keys and disposable PostgreSQL |
| [`check_oauth_readiness.py`](../backend/scripts/check_oauth_readiness.py) | Three providers passed URL and state checks, YouTube S256 passed, both tokens round-tripped | Ephemeral credentials, no upstream calls |

The validation dataset identifier is `6d607724fdcbc55e311fd8c42abfac1764d9982b9b37280104efb723db4ebc7c`. We trained on 12,397 posts. The first 28 days of `TUNING` supplied 1,111 calibration observations. The next 28 days supplied 1,116 evaluation observations, starting at noon UTC on 7 December 2024 and ending just before noon UTC on 4 January 2025. This diagnostic left `FINAL_TEST` sealed.

### 7.2 Separate MiniLM benchmark on DEMO_SEED

The earlier [Trend Scout evaluation](../PROJECT_STATUS.md#prompt-03-verification) used the synthetic final window. All 60 topics met eligibility at noon UTC on 4, 11, 18 and 25 January and 1 February 2025. Each origin forecasts four weeks. Adjacent forecasts overlap. We cannot treat them as five independent months.

The [scoring code](../ml_engine/agents/trend_scout/evaluate.py) ranks topics by growth, breaking ties by absolute change and then topic ID. The random baseline samples a ranking but carries forward the last four weeks of volume for error calculations. Its MAE therefore measures persistence. MAPE excludes zero actual counts.

| Method | Precision@10 | Recall@10 | NDCG@10 | Four-week MAE, posts | MAPE |
|---|---:|---:|---:|---:|---:|
| ARIMA | 0.640 | 0.640 | 0.706 | 2.63 | 16.75% |
| Damped Holt | 0.520 | 0.520 | 0.611 | 2.91 | 18.40% |
| MA8 | 0.400 | 0.400 | 0.452 | 3.15 | 19.79% |
| Last month’s fastest growers | 0.040 | 0.040 | 0.066 | 7.14 | 43.12% |
| Random choice, 100 seeds | 0.165 | 0.165 | 0.170 | 3.84 | 23.33% |

[Influencer Intel](../PROJECT_STATUS.md#prompt-04-verification) evaluated 2,176 final posts. The history-only API model covered 75.78% with mean absolute error 4,214.14. Supplying a draft and schedule raised coverage to 77.57% and reduced that error to 4,154.49. Mean width also increased from 8,238.90 to 8,924.36 performance units. The extra coverage came with wider intervals.

[Campaign Auditor](../PROJECT_STATUS.md#prompt-05-verification) paired 96 evaluation histories with each of the three alterations. The resulting 288 pairs reuse the same controls. The Auditor reached F1 0.948 and ROC-AUC 0.981 against Largest Jump’s 0.697 and 0.653. On spikes alone, Largest Jump had higher recall, 98.96% against 84.38%. If a reviewer cares mainly about missed spikes, the simpler comparator has a real advantage.

### 7.3 Staging failures we expected and one we had to fix

The first staging launch exposed a dependency declaration error. A later Windows shutdown produced a socket warning. We fixed both before the clean run recorded in the [staging log](../PROJECT_STATUS.md#staging-validation--29-december-2026). The rejections below are deliberate [integration checks](../tests/backend/test_staging_delivery.py).

| Exercise | Observed response | What we checked |
|---|---|---|
| Corrupted model or inference before promotion | HTTP 409 | No unverified candidate served |
| Brand, officer-role or creator promotion | HTTP 403 each | No promotion outside Admin |
| Admin promotes valid candidate | HTTP 200 | One matching audit record and two matching predictions |
| Signed purchase with matching promo and UTM | HTTP 200 | One `TRACKED_DIRECT` event for ₹1,234.56, no estimated purchase |
| Tampered body or expired timestamp | HTTP 401 | Rejected before crediting a sale |
| Wrong UTM or conflicting event ID | HTTP 409 | No second purchase |
| Identical retry | HTTP 200, `duplicate=true` | Revenue unchanged |

View-based regret stayed at 3.8462% before and after the purchase. That is useful evidence of separation. A revenue event should not alter a comparison measured in views.

The OAuth preflight rejected a mismatched browser cookie, tampered state and replay. It also matched the YouTube S256 challenge to the outgoing verifier using a local transport. Instagram and TikTok use state without PKCE in these adapters. All three runtime connectors reported `NOT_CONFIGURED` and disabled in the recorded preflight. Passing a local callback check says nothing about provider approval.

## 8. What remains before production

### 8.1 Run the official data without losing the baseline

The official competition CSV is pending. Preserve [the Markdown diagnostics](VALIDATION_DIAGNOSTICS.md) and [their JSON source](VALIDATION_DIAGNOSTICS.json) first. The evaluator writes both files in place. With the project environment active and the supplied file at the documented location, run this from the repository root.

```sh
python ml_engine/scripts/evaluate_validation_suite.py --csv data/raw/competition.csv
```

Check the resulting `BENCHMARK_CSV` label and dataset identifier. Revisit Mid coverage, the missing Macro sample and sparse spike windows before changing any threshold. For allocation, we would next measure how much regret survives when future posting availability is held constant. The present replay cannot answer that question.

### 8.2 Obtain real grants and verify checkout

[Social Connect](SOCIAL_CONNECT.md) still needs registered HTTPS callbacks, Meta Advanced Access, Google production OAuth verification for YouTube and TikTok Display approval in the intended region. We need a real grant, sync and revocation with each approved provider. TikTok’s requested scope covers profile and video metadata. Private audience analytics remain outside that scope.

The production signal publisher still needs independent acceptance with consented inputs. The staging promotion route exists only in the loopback runner. A merchant must also demonstrate signed purchase delivery and retries from its own checkout. Billing and creator payouts remain unconfigured.

### 8.3 Check the deployment target

The [local readiness check](../PROJECT_STATUS.md#application-commit-readiness--30-december-2026) found the demo database at `011_internal_verifiers` and the separate host database at `010_operations`. Before serving the updated backend elsewhere, apply the migration to the intended database and review legacy agency access. A working demonstration on one database cannot establish that another has the reviewer protections.

# Architecture decisions

## ADR 001 — Local services and ownership

Accepted in Prompt 00. Compose runs PostgreSQL 16 with pgvector available,
Redis 7, FastAPI, ARQ and Vite. The optional `graph` profile keeps Neo4j 5
outside the startup path and the health contract. Development ports bind to
loopback. The database maps host 15432 to container 5432 because Windows
PostgreSQL instances occupy both 5432 and 5433. Containers use service names.
Host commands use the root `.env`.

The API owns one async SQLAlchemy engine and one Redis client per application
lifespan. Requests share pools. Shutdown closes both. Alembic uses the same
database URL and the declarative metadata in `backend/app/database.py`.
Prompt 01 introduces the first schema revision. Enabling the vector
extension in a database is a separate migration when it is needed.

## ADR 002 — Service health

Accepted in Prompt 00. Vite proxies the API and its documentation, so the
browser uses relative paths. No secret travels in Vite environment variables.
The API probes its two core dependencies concurrently, without a fallback
dataset or a cached success. This measures readiness, not process liveness.
See [API conventions](API_CONVENTIONS.md).

## ADR 003 — Workers and ML boundaries

Accepted in Prompt 00. ARQ uses the queue `sir:infra:jobs`. Its only registered
function reads the length of the Redis Stream `sir:infra:diagnostics` with
`XLEN` at startup or on demand. It neither creates events nor consumes them.
The queue and stream have separate keys. No domain jobs are registered.

`ml_engine/` is the importable package. The original `ml/` directories
remain untouched. Imports load no models, files or network clients.

| Source | Boundary for future work |
| --- | --- |
| DEMO_SEED | Demo-only storage, jobs and outputs |
| BENCHMARK_CSV | Offline evaluation only, confined to the benchmark harness |
| PRODUCTION/OAUTH | Authorized live data only, scoped to the owning account |

Keep storage, queues, caches, and outputs separate by source. Never fall back
between sources. No ingest, predictions, private spending estimates or
verification evidence exist in this bootstrap. OAuth flags are off by default.
The competition rate card is a reserved configuration choice only.

## ADR 004 — Accounts, profiles and authorization

Accepted in Prompt 01. In `001_core_schema`, profiles have the same UUID as
their user. Brand and agency user IDs identify grantee organizations until
multi-user organizations exist. Consent grants scoped reads only. The creator
retains write access. Session rows and the current stored role are authoritative
on every authenticated request. Administrative provisioning is interactive and
CLI-only. See [security decisions](SECURITY.md).

Unknown post metrics are nullable. Each post requires an explicit source and
has a source-specific platform identity. The API's SQLAlchemy session filters
ORM post queries to OAUTH_VERIFIED. The nullable topic UUID is reserved until
a taxonomy is defined. No ingest path or provider verification is implied.

## ADR 005 — Immutable benchmark snapshots

Accepted in Prompt 02. Prompt 01 requires a real account for every creator
profile and a platform for every social post. The competition CSV supplies
neither, so revision `002_benchmark_snapshots` adds isolated dataset and
observation tables. Each observation keeps the creator ID and name as
published. This avoids inferring identities or joining later profile values
into earlier rows. No provider or login data is synthesized.

Identical normalized datasets share a snapshot ID. Each snapshot has a
single UTC cutoff. PostgreSQL computes its split labels and rejects updates.
Demo data is generated offline only. The [benchmark guide](BENCHMARKS.md)
documents file formats, cutoffs and how to apply the fit guard.

## ADR 006 — Frozen topics and offline rolling forecasts

Accepted in Prompt 03. Use the validated UTC snapshot, fit the topic mapper
and forecasting coefficients on TRAIN, then assign later observations in
timestamp order. Generate all five forecasts before scoring. Use ARIMA for
the published series, with no model selection on FINAL_TEST.

Publish one JSON snapshot per offline source by atomic file replacement.
FastAPI reads validated JSON through a read-only mount and never loads the
joblib classifier. The local demo is clearly marked. Competition results
require an explicit source and an active ADMIN session. See the
[Trend Scout guide](TREND_SCOUT.md) for the metric definitions.

## ADR 007 — Next-post forecasts with and without a draft

Accepted in Prompt 04. A creator ID alone supplies neither future text nor
a publication date. Fit separate CatBoost quantiles for history alone and
for a known draft with a scheduled time. Use independent TUNING adjustments
and report both on the same FINAL_TEST posts. The GET route serves the
history-only forecast. Earlier observations feed later histories, including
within a holdout, without updating model weights or calibration.

Use the same source separation and read-only JSON publication as Trend
Scout. Model deserialization and SHAP computation happen offline. See
[Influencer Intel](INFLUENCER_INTEL.md) for features, assumptions and units.

## ADR 008 — History risk and campaign fit

Accepted in Prompt 05. Use disjoint creator groups for reference fitting,
synthetic calibration and evaluation of complete histories. Keep the global
TRAIN-only topic representation fixed throughout. Preserve original histories
and evaluate alterations on transient copies. Classify irregular history
signals independently of the submitted campaign criteria so changing a brief
cannot change a creator's history risk.

Serve aggregate evidence and evaluate brief fit from a read-only local
snapshot. Keep normalized captions and vectors inside the service and
exclude generated snapshots from Git. The [Campaign Auditor guide](CAMPAIGN_AUDITOR.md)
describes the calibration population and evidence limits.

## ADR 009 — Integer recommendations and explicit approval

Accepted in Prompt 06. Use OR-Tools CP-SAT with integer INR constraints
and a scaled utility objective. The first post and creator-selection
variables are equal. This prevents satisfying the diversity minimum with
unfunded creators. Exclude hard conflicts before calculating the exact
minimum spend. Only a proven optimum can become a proposal.

Rebuild historical agent signals from TRAIN and early TUNING. Freeze the
validation result before publishing the latest follower and topic mapping.
The API requires matching source, dataset, time and embedding metadata.
Use source-specific configured rates for offline creators, whose identifiers
have no verified link to live user accounts.

Optimizing creates an immutable proposal. A matching approval row is the
sole source of ACTIVE status. Owner authorization, an explicit confirmation,
database checks and an append-only snapshot preserve the decision.
Simulations have no side effects. See [Spending Planner](SPENDING_PLANNER.md).

## ADR 010 — Rebuildable, source-scoped marketing graph

Accepted in Prompt 07. Keep public ads, tracking observations, forecast
deltas and job runs in PostgreSQL. Use a single graph contract for
production Neo4j and the PostgreSQL fallback. Rebuild from eligible records
to remove stale associations and recover from a cross-store interruption.
Bound graph exploration and require administrator access to operational
relationships. Keep public ad responses on a strict allowlist. Record
semantic matches separately until a permitted source supports an edge.
See the [intelligence guide](INTELLIGENCE.md) for evidence and refresh rules.

## ADR 011 — Evidence and human approval for product promotion

Accepted in Prompt 08. Keep the requested revision ID `003_trustgate_agency`
as the child of `004_intelligence`. Scope delegation by brand and campaign.
Keep uploaded evidence encrypted and restrict downloads to independent internal reviewers.
Automated screening can flag gaps. An administrator or provisioned verification officer must review the
evidence and explicitly grant a dated approval. Recheck eligibility when
listing, applying, requesting a sample and dispatching it.

Store unpaid reviews independently from promotional content and require
the correct creator and a confirmed sample. Expose disclosures as seven
checks with limitations. See the [TrustGate guide](TRUSTGATE.md).

## ADR 012 — Social authorization and viewer-specific disclosure

Accepted in Prompt 09. Bind one-time OAuth state to provider, browser and
active user session. Encrypt credentials by account and field. Give the
sync worker only the encryption key it needs from the application's auth
configuration. Recheck the connection before writing late results.

Read consent on each passport request and restrict private projections by
scope. Link new observations to their specific social account. Preserve
legacy intelligence inputs while excluding disconnected accounts. Require
source-matched live model outputs. See [Social Connect](SOCIAL_CONNECT.md).

## ADR 013 — Campaign authorization and attribution

Accepted in Prompt 10. A live execution references the product opportunity
and a source-specific planner snapshot. Use the existing solver and human
approval table. Freeze the selected allocations and compare them to that
snapshot in PostgreSQL before activation. Recheck product validity and
authorization when activating. One platform per creator keeps direct
revenue attributable to a unique platform.

Record signed checkout events once per event ID. Keep modeled impact
separate from direct totals. Re-solve counterfactuals against the original
pool with its original budget and caps. Use observed outcomes for hindsight
only. Label substitute posts as proxies and withhold regret when a feasible
outcome is missing. See [campaign execution](CAMPAIGNS.md).

## ADR 014 — Shared screens and scoped dashboard

Accepted in Prompt 11. Parse the [RBAC matrix](RBAC_MATRIX.md) in the API
and test the frontend snapshot against the same table. Apply ownership,
grant and active client checks on the server. The UI guard handles navigation
and the denial page. Aggregate real metrics in the authenticated workspace
endpoint. Keep access tokens in memory and rotate the HTTP-only cookie.
Optional Google login requires an explicit account link. It cannot create
users. See [frontend setup](FRONTEND.md).

## ADR 015 — Separate forecast snapshots from live intelligence

Accepted in Prompt 12. Load all topic details from one source-specific
Trend Scout catalog so that changing topics cannot mix forecast dates or
datasets. Use keyword categories for navigation. Load chart and graph code
on demand. Keep the keyboard-accessible graph directory available alongside
the desktop canvas and use it as the mobile interface.

The API rechecks visibility and campaign permissions when reading the
graph. Derive purchase counts from authorized direct tracking events on
read so the cycle does not need to persist transaction details. Public ad
activity uses first-seen counts. See [intelligence](INTELLIGENCE.md).

## ADR 016 — Creator visibility and separate permission scopes

Accepted in Prompt 13. Public discovery and profile views use active creator
profiles, explicit rate publication and source-matched social observations.
Only public YouTube views contribute to public performance. Discovery uses
creator-declared audience fit and descriptive historical consistency.
Analytics grants enable engagement filtering. Audience grants enable
demographics. Live forecasts require an analytics grant or the creator's
own session and a matching authorized model artifact.

Each social account belongs to exactly one creator, brand or agency.
Owner checks apply to OAuth, sync and disconnect. Organization connections
cannot grant access to a creator. Marketplace declines are independent of
applications and scoped to a single creator. Offer terms are supplied by
the submitter and kept separate from verification evidence and planner costs.

## ADR 017 — Review history and evidence disclosure

Accepted in Prompt 14. Store TrustGate events in the same transaction as
the check or decision. A PostgreSQL trigger rejects updates, deletes and
truncation. The client sends the last event ID on review writes to detect
stale forms. Existing audit actions retain their original timestamps and
actors without reconstructing prior notes.

Public references disclose only the cited document type and ID. Keep
product photos and unpaid review attachments encrypted and separate from
documents eligible to support verification. The public marketplace uses
an explicitly supplied HTTPS image. Sample coordination uses shipment
permissions. Paid posts follow campaign access and disclosure rules.

## ADR 018 — Campaign previews and approval

Run draft previews against the same consented campaign inputs and OR-Tools
constraints as the saved plan. Keep offline experiments isolated. Treat
the target creator count as a minimum across recommendations, sensitivity
analysis and hindsight comparisons. Existing campaigns default to four.

Bind the owner's single-budget preview to its inputs and allocation with a
revision. Recompute on save and reject a stale revision. Keep approval and
activation separate. Recheck consent before showing saved signals. Render
INR flows with D3 Sankey and label forecast ranges separately so that
views and rupees never share a scale.

## ADR 019 — Operations, telemetry and identity controls

Read each offline evaluation from its source-specific validated snapshot.
Keep prior run summaries with the corresponding source and dataset.
Never infer executions before history collection started. Show current
connector observations and scoped product and campaign events separately.
Use a non-secret presence indicator to report worker Meta configuration.
The admin retry API accepts only current failures of allowlisted jobs.
It never accepts arbitrary function names or serialized arguments.

Store private preferences separately from public profiles. Record manual
identity decisions independently of email verification and product approval.
Keep administrator provisioning in the CLI. Team invitations are in-app
and bind to an existing account ID. They cannot bypass the screen matrix.
Recheck credentials before changing login identity, deactivating or deleting.
Protect the last active administrator and retain database constraints on
campaigns, reviews and evidence. Managed deletion requests require human review.

# Campaign execution and attribution

Run `docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head`
with PostgreSQL running, then `docker compose up -d --build --wait`. The full revision
`004_campaigns_attribution` follows `005_social_connect`. Use [Swagger](http://127.0.0.1:8000/docs)
for request fields. All campaign routes below start with `/api/v1/campaigns`.
Dates are UTC, budgets are whole INR and conversion amounts support paise.

## Run a campaign

1. The owning brand, its active product partner or an admin sends `POST /api/v1/campaigns`.
   Supply the TrustGate product ID, name, brief, target audience, topics, budget,
   platforms and dates. Revision `009_campaign_target` adds `target_creators`,
   a minimum of 4–500 distinct creators, defaulting to four. The optional agency must have an active engagement for
   the product. The new execution ID is separate from the existing product
   opportunity reference used for applications and partner access.
2. After the trusted inputs below are available, send `POST /{id}/preview`
   with `{"budgets":[1000000]}` for one recommendation or
   `{"budgets":[1000000,600000]}` to compare up to three budgets. Each runs
   OR-Tools without changing the draft. Only the owner with current access gets
   a revision for a single draft preview. Send that revision and the reviewed
   `budget` to `POST /{id}/plan`. A changed recommendation returns 409 and
   requires a new review. Existing API clients can still plan the original
   draft budget without a request body. Retrieve the saved allocation via
   `GET /{id}/recommendation` and submit with `POST /{id}/submit`. Comparisons
   after saving use the frozen candidate pool and recheck permissions.
3. Only the owning brand can approve with `POST /{id}/approve` and
   `{"confirm":true}`. This records an immutable human decision. The brand
   separately calls `POST /{id}/activate` within the scheduled dates. Approval,
   current TrustGate verification, creator access, partner status and an HTTPS
   destination are required. Activation creates deliverables and one unique
   redirect and promo code per creator. This service does not move money.
4. The creator reads `GET /{id}/assignments/me` and sends `post_id` and
   `published_post_url` to `POST /{id}/deliverables/{delivery_id}/submit`.
   The post must belong to that connected account and fall within the campaign.
   The manager checks the URL and advertising disclosure and posts
   `{"ad_disclosure_verified":true}` to the sibling `/publish` action.
   This records a human review of an existing post. It does not publish to
   social media. The brand calls `/verify` to capture available synced metrics
   and submit the observation to the intelligence loop.
5. The owner calls `POST /{id}/complete` or `POST /{id}/cancel`. Completion
   stops redirects. Unverified placements remain visible as incomplete.
   Use a new draft to change a frozen plan.

Use `GET /assigned/me` as a creator to find your campaigns. A manager with
graph access can query `GET /{id}/analytics/ripples` after activation.
The viewer follows public evidence from this campaign's posts. A relationship
does not prove that the campaign caused a conversion.

## Live input contract

The API reads server-published files from read-only mounts. Do not copy
`DEMO_SEED` or `BENCHMARK_CSV` outputs into these folders. The publisher
must generate real, consented predictions and validate weights before publishing.

- `artifacts/planner/oauth_verified/{campaign_id}.json` must satisfy
  [LivePool](../backend/app/schemas/campaigns.py). Include the campaign UUID,
  `data_source_type=OAUTH_VERIFIED`, a timezone-aware `as_of` between creation
  and planning, `split=TUNING`, validated `weights` (risk, trust, growth)
  and 4–500 `signals`. Each signal supplies an account UUID, topic, topic
  growth, trust risk, brief fit, flags, avoid-list conflict and critical block.
  The publisher must evaluate the specific brief and exclusions. These signals
  cannot be submitted by an API client.
- `artifacts/influencer_intel/oauth_verified/{account_id}.json` must satisfy
  [LiveForecast](../backend/app/services/creator_passport.py). The latest
  account post, sync time, forecast timestamp, creator and views metric must
  agree with the manifest and database. See [Social Connect](SOCIAL_CONNECT.md).
- Select one synced account per applicant. Each needs read insights and current
  brand consent for private analytics. Rates come from the competition tiers
  or the creator's configured rate card. A missing or invalid manifest returns
  503. Insufficient eligible applicants or budget returns 422.

The live model publisher and checkout sender are external dependencies.
The isolated pytest workflow exercises the contract without writing to these
directories or connecting to a social network or merchant.

## Redirects and signed conversions

Share `GET /t/{short_code}` or `GET /api/v1/track/{short_code}`. Each accepted
request counts one click, including repeated requests. Redirects use the
product destination pinned during activation and check current product approval.
Use the promo code or pass the short code to checkout through the merchant's
own integration. Plain redirects preserve the destination. The monitoring
screen shares links with `?utm=1` to tag the destination with source, medium,
campaign ID and creator-specific short code.

Configure a dedicated `CONVERSION_WEBHOOK_SECRET` with at least 32 random bytes
encoded as a secret string in the backend and merchant. Recreate the backend
after changes. Blank or short values disable ingestion with HTTP 503.

Send `POST /api/v1/webhooks/conversions` with a globally unique `event_id`,
`event_type` of `SITE_VISIT` or `PURCHASE`, timezone-aware `occurred_at`, and
exactly one of `promo_code` or `short_code`. Include `revenue_inr` for a purchase,
preferably as a decimal string. Do not send an attribution label.
An optional signed `utm` object may include the four redirect tags together.
Supply `utm_source=spend_it_right`, `utm_medium=creator`, the campaign UUID
as `utm_campaign` and the link's short code as `utm_content`. The campaign
and link must match the submitted attribution key. Mismatches return 409.
The existing tracking link identifies the campaign and creator in storage.

Set `X-Timestamp` to the current Unix time in seconds. Set `X-Signature` to
the lowercase hex HMAC-SHA256 using the configured secret string as UTF-8
bytes over the ASCII timestamp, a single dot and the exact JSON body bytes.
Sign again on retry and keep the event ID and data unchanged. Requests have
a five-minute signature window. Conflicting reuse of an event ID returns 409.
A delayed event must have occurred while the campaign was active.

## Reporting

Use `GET /{id}/analytics` for totals, creator and platform breakdowns and
copilot alerts. CPA divides allocated INR by tracked purchases. ROAS divides
tracked revenue by allocated INR. Budget utilization measures allocation.
These are planning costs, with no payment settlement data. Only direct events
enter the funnel. Model-attributed impact stays separate and is null when
absent. No attribution model is inferred from clicks. Unknown views and
incomplete engagement totals (likes, comments and shares) remain null.
Forecast errors compare only the posts with observed views.

Append these paths to the analytics route.

| Path | Interpretation |
| --- | --- |
| `/time-machine/{creator_id}` | Up to 548 days of authorized monthly history, content shifts, delivery reliability and irregular spikes. Check `full_year` before interpreting a year of history. |
| `/autopsy` | Actual views against the plan median, creator deviations, planning-time topic momentum and direct funnel evidence. A partial record yields `INCOMPLETE`. |
| `/fatigue` | Falling views against the prior 60-day median for repeat creators or at least 75% overlap in comparable age distributions. |
| `/collaborations` | Public creators with shared graph topics, complementary niches or topics, and under 50% age-distribution overlap. |
| `/counterfactual/{creator_id}` | Re-solve without one hired creator using frozen weights, constraints and budget. A feasible replacement may leave a reserve. |
| `/budget-regret` | Completed campaigns only. Re-optimize observed slots and divide the performance gap by the hindsight optimum. Missing feasible observations or a zero optimum yield a null score. |

Reports recheck current private grants and account connections. Replays
require access to the full original candidate pool. Audience comparisons
also require demographics grants on both accounts. Agencies see delivery
history for their authorized campaign only. Age distributions cannot
identify individual audience overlap. The replay uses verified placement
views followed by other same-window posts as explicitly labeled proxies,
using the latest available view counts for those posts. It applies no
additional fatigue discount to observations. Alternative outcomes are
estimates and cannot establish causality.

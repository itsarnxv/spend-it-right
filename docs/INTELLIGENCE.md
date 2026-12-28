# Marketing intelligence

## Run the worker

Apply migration 004 before starting the updated worker. From the project root with
a configured local environment, run the following commands.

```powershell
docker compose up -d --wait postgres redis
docker compose build backend workers
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up -d --wait backend workers
docker compose exec workers python -m workers.tasks.intelligence_cycle
```

ARQ also runs the cycle every quarter hour on `sir:infra:jobs`. A PostgreSQL
transaction advisory lock skips overlapping runs. The stages observe inputs,
understand relationships, remember observations, compare weekly activity,
learn from attributed outcomes and recommend follow-up actions.

For a local PostgreSQL graph, keep `GRAPH_BACKEND=postgres`. For Neo4j, set
`GRAPH_BACKEND=neo4j` in the ignored local environment, start
`docker compose --profile graph up -d neo4j` and recreate the backend and
workers. Wait until Bolt is ready, then run one cycle. Host processes use
`NEO4J_URL` and containers use the Compose service name. Use a separate
`GRAPH_NAMESPACE` for each deployment and a dedicated database role.
The driver creates a unique constraint on marketing namespace and ID.

The worker owns the entire graph in this namespace or the two PostgreSQL
graph tables. Each cycle rebuilds the authorized projection and prunes stale
links. Keep hand-entered data elsewhere. Neo4j commits separately from
PostgreSQL. A failed subsequent stage can leave Neo4j ahead until the next
successful refresh. Switching backends requires a refresh before serving the
new graph. The worker never silently switches graph stores during an outage.

## Inputs and permissions

The live post reader uses the existing PostgreSQL connector output. It requires
`OAUTH_VERIFIED`, an active user, a public creator profile and a non-revoked
account for the same creator and platform in ACTIVE, SYNCED or OK state.
Only accounts with the normalized `read_insights` scope contribute performance
measurements. No demo model, benchmark dataset or OAuth token is loaded by
this cycle. Social provider synchronization must populate the authorized tables.
An account change takes effect on the next successful projection refresh.

Use the following host commands with a configured Python environment and
trusted JSON arrays from real sources. Keep input files under ignored `data/`.
These operator commands write directly to the configured database.

```powershell
python -m backend.scripts.import_intelligence ads data/public_ads.json
python -m backend.scripts.import_intelligence events data/campaign_events.json
```

- Each public snapshot requires `advertiser_name`, uppercase `platform`,
  `ad_external_id`, `first_seen_at` and `last_seen_at` with time zones.
  Optional keys are `brand_id`, `creative_url`, `ad_copy`, `product_category`,
  `cta_text`, `landing_page_url` and `data_source_label` (PUBLIC_SNAPSHOT).
  Supply public HTTPS URLs without credentials. Query strings and fragments are
  stripped. Extra fields fail validation. Platform and external ID identify one
  ad. Repeat observations retain the earliest and latest timestamps and the
  newest metadata.
- Each tracking record requires a unique `event_id`, an existing verified
  `post_id`, a timezone-aware `occurred_at` on or after publication,
  `campaign_id`, `brand_id` and `brand_name`. Use the same brand identifiers
  across sources. Event IDs are immutable and replays are ignored.
  Use `original` for a campaign root. Optional campaign metadata includes
  `product`, `audience`, `competitor_ids`, `brand_handle`, `creator_handle`,
  `hashtags` and `tracked_links`. Include the @ and # prefixes. Only provide
  `submitted_parent_id` for a creator's actual submission and
  `converted_from_post_id` for an attributed tracking event.
  The operator authenticates this evidence upstream. This importer does
  not prove authorship. Never submit test fixtures to a live database.
- Supply a real `predicted` value with `predicted_at` strictly before publication
  in the same units as the recorded performance. The cycle upserts the latest
  actual minus predicted difference per event. An absolute difference divided
  by max(1, predicted) over `RECALIBRATION_THRESHOLD` (default 0.30) triggers
  a review. No model is automatically retrained.
- The optional [Meta Ad Library adapter](https://developers.facebook.com/docs/graph-api/reference/ads_archive/)
  uses `META_AD_LIBRARY_TOKEN` and `META_AD_SEARCH_TERMS` in the worker.
  Configure the country and Graph API version in the local environment.
  Availability depends on provider access and market coverage. The connector
  requests IDs, advertiser names and creative copy. First and last seen refer
  to observation times. Pagination stops after ten pages and rejects incomplete
  results. Narrow the search if that limit is reached.

## Read the results

All paths below are relative to `/api/v1`. Sign in as a brand, agency or admin for `/ads`
and `/ads/competitor-comparison`. Both support `limit` and `offset`. The first
accepts exact `platform`, `category` and `advertiser_name` filters plus
case-insensitive `search` across advertiser, brand ID, copy, call to action
and category. Use `/ads/filters` for available platforms and categories.
The comparison counts
distinct observed ads grouped by platform and advertiser, including first
observations in the two most recent seven-day windows. Each result explicitly
sets `private_spend_available` to false. No private targeting, spend,
impressions or conversion metrics are returned.

An ADMIN bearer token returns detailed run logs. Other roles receive
stage and source statuses and topic-level alerts. Influencers receive only
their own social accounts and posts, with no ad activity. Brands and
agencies can see account health for authorized connections. Their post feed
includes eligible public posts. The API limits results to 50 accounts
and the 12 latest posts, with caption excerpts of up to 360 characters.

- `/intelligence/status` shows ten recent runs, stage counts, source health,
  restricted and failed inputs, last sync time and the first 100 items from
  the most recent successfully refreshed feed. A PARTIAL run used available
  sources. RESTRICTED indicates missing access. EMPTY indicates no observed
  records. FAILED indicates an error. A failed run preserves the prior feed.
- `/intelligence/opportunities` pages through the latest feed with `offset`
  and `limit`. A warning requires at least two posts and double the preceding
  week's topic volume. The watch list reports increases in first-seen ads.
  A creator anomaly requires at least five times the prior median of three to
  ten posts on that platform. These signals warrant review. A shared topic
  suggests a connection and does not establish a partnership. Pair expansion
  covers topics observed across two to fifty creators.
- `/graph/explore` returns nodes, directed edges and a truncation flag.
  Start without an ID, then pass the clicked node's exact `id` as `node_id`.
  Exploration follows incoming and outgoing edges. Default depth is two,
  maximum four. The default node limit is 100, maximum 250. A brand can
  connect to creators and trends through its attributed content. Public
  post visibility and campaign access are checked at read time. A
  `Conversion` node summarizes directly tracked purchases by campaign
  for authorized viewers. It has no merchant identifiers or private
  advertiser metrics. The graph excludes benchmark and demo inputs.

## Ripple evidence

A responding post must be strictly later than its predecessor and within
14 days of the original campaign post, including day 14. A RIPPLED_FROM
edge points from response to predecessor. Its evidence includes the
campaign, original post, creator IDs, source event ID and confidence.
Heuristic confidence values are 1.0 for a submitted parent, 0.95 for
a tracked link, 0.90 for a same-platform creator mention and 0.75 for a
campaign hashtag. These values are uncalibrated review heuristics.

For semantic review, provide the same named `encoder` and compatible
`embedding` vectors on the root and candidate tracking records. Cosine
similarity of at least 0.90 without direct evidence produces a
SEMANTIC_REVIEW item. Only the four permitted provenance types can produce
a persisted edge. Similarity alone cannot prove a creator submitted a link.

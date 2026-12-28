# API conventions

Use `/api/v1` for versioned HTTP endpoints, UTF-8 JSON bodies and snake_case
field names. FastAPI serves its schema at `/openapi.json` and the interactive
reference at `/docs`. Return only the documented fields. Keep secrets,
connection URLs, internal exception details and tracebacks out of responses.

## GET /api/v1/health

This read-only readiness check accepts no body and requires no login. Each
call runs PostgreSQL `SELECT 1` and Redis `PING` concurrently with a three-second
timeout per check. Responses use `Cache-Control: no-store`.

| HTTP status | Field `status` | Meaning |
| --- | --- | --- |
| 200 | `healthy` | Both dependencies responded successfully |
| 503 | `degraded` | At least one check failed or timed out |

The `postgres` and `redis` fields each contain `ok` or `unavailable`. A valid
503 establishes that the API responded. If the API cannot be reached or the
body is invalid, clients must treat the dependency states as unknown.
The endpoint does not check workers, migrations, optional Neo4j or OAuth.

The local React page requests fresh status every 30 seconds while active and
on manual refresh. It allows six seconds for a complete HTTP response.

## Authentication and user accounts

See the [endpoint guide](../backend/README.md). Send JSON with only the
documented keys. Send the access token as an Authorization bearer header.
Refresh uses the HttpOnly cookie and an empty body. Browser clients should
use relative URLs through the same origin. Sensitive responses use no-store.

Registration returns 201. Public ADMIN registration returns 403. Invalid
credentials or revoked sessions return 401. An authenticated caller lacking
permission receives 403. A session outside the caller's account returns 404.
Conflicts return 409 and invalid input returns 422 without echoing values.
Rate limits return 429. Logout, session deletion and TOTP confirmation
return 204 without a response body.

## Benchmark uploads

Use `POST /api/v1/admin/benchmarks/ingest` with an ADMIN bearer token and one
multipart `file`. The `dry_run=true` query option validates without writing.
The [benchmark guide](BENCHMARKS.md) describes the JSON report, limits,
idempotency and provenance restrictions.

## Marketing intelligence

Sign in to read intelligence data. Brands, agencies and admins can explore
the graph and public ad observations. Private spend is unavailable. All four
roles may read scoped status and opportunities. Only admins see full run logs. See the [intelligence guide](INTELLIGENCE.md) for
query parameters, pagination, source health and ripple evidence.

## TrustGate

The public product passport exposes itemized check results and evidence
identifiers. Original evidence requires ADMIN access. Truth reviews have
their own unpaid collection. See the [TrustGate guide](TRUSTGATE.md) for
request fields, shipment transitions and campaign permissions.

## Social connections

The provider discovery route reports capabilities and configuration
without secrets. The callback validates one-time state and browser
binding. The creator passport omits unauthorized sections. See
[Social Connect](SOCIAL_CONNECT.md) for grants and revocation.

## Creator network

Use `GET /creators` with `q`, `niche`, `location`, `language`, `platform`,
`audience_fit`, `pricing_tier`, `follower_tier`, `consistency`,
`min_avg_views`, `min_engagement`, `sort`, `direction`, `limit` and `offset`.
Only public creators appear. The engagement filter and ranking use
consented rows only. The public `GET /creators/{id}` profile never
includes private history, forecasts or demographics.

Product submission accepts optional `image_url` (HTTPS), `compensation`,
`deliverables`, `eligibility` and a timezone-aware `application_deadline`.
The marketplace excludes expired reviews, closed deadlines and the viewer's
declined listings. Use POST on `/marketplace/opportunities/{product_id}`
with suffix `/apply`, `/samples` or `/decline` for creator-only actions.

## Campaigns

Use explicit POST actions to submit, approve and activate a campaign.
The owner approves the exact allocation with a positive confirmation.
Tracking redirects return 302 and stop with 410 after the promotion closes.
Signed merchant events use a stable event ID on retries. Reports keep
`TRACKED_DIRECT` revenue separate from `MODEL_ESTIMATED` impact and preserve
missing measurements as null. See the [campaign guide](CAMPAIGNS.md).

## Workspace

The [screen matrix](RBAC_MATRIX.md) drives navigation and screen access.
Use `GET /users/me/profile` for editable fields and `GET /overview` for the
role-specific dashboard. Screen checks use `GET /screens/{number}` with
`object_id` on parameterized routes. Read and write endpoints enforce
their own resource checks. The ad library now requires sign-in and rejects
influencer access. See the [frontend guide](FRONTEND.md).

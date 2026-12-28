# Social Connect and the Creator Data Passport

## Local setup

Run the following commands from the repository root with the existing
local environment. New installations can initialize it with
`python scripts/setup/init_env.py`. Existing local secrets are preserved.

```powershell
docker compose up -d --wait postgres redis
docker compose build backend workers
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up -d --wait backend workers
Invoke-RestMethod http://127.0.0.1:8000/api/v1/social/providers
```

Provider credentials are optional. The discovery route returns NOT_CONFIGURED
for missing credentials, DISABLED for a configured provider whose flag is
off, or READY when configured and enabled. READY only describes local
configuration. It does not confirm app approval, scopes or API availability.

For a real connection, register the exact redirect URI with the provider.
Use a fixed public HTTPS origin in `SOCIAL_CALLBACK_BASE`, ending in
`/api/v1/social`. Append the lowercase platform name and `/callback`.
The default loopback URL is for development with providers that permit it.
Use the same hostname and scheme for the start request and the callback
so the browser sends its binding cookie. Do not mix localhost and 127.0.0.1.
Configure proxies to omit OAuth query strings from access logs.

Add the relevant keys from `.env.example` to the ignored `.env`. For
YouTube these are `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` and
`ENABLE_YOUTUBE_OAUTH=true`. Use the corresponding INSTAGRAM, FACEBOOK,
TIKTOK or LINKEDIN prefix for another provider. The TikTok client ID field
holds its client key. Recreate the backend and worker after configuration
changes with `docker compose up -d --wait backend workers`.

| Provider | Requested access and implementation limits |
| --- | --- |
| [Instagram business login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login) | Creator or Business profile, recent media, [media insights](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media/insights) and available age breakdowns. Requests `instagram_business_basic` and `instagram_business_manage_insights`. Personal accounts need a professional account switch. |
| [YouTube](https://developers.google.com/youtube/analytics/reference/reports/query) | Enable Data API v3 and Analytics API. Requests only `youtube.readonly` and `yt-analytics.readonly`. Fetches owner channel, public videos and the previous 28 complete days of available viewer age and gender percentages. Uses [Google's server-side flow](https://developers.google.com/identity/protocols/oauth2/web-server) with PKCE and offline access. |
| [TikTok Display API](https://developers.tiktok.com/doc/display-api-get-started) | Basic profile and public video metadata using `user.info.basic` and `video.list`. No private analytics. |
| [Facebook](https://developers.facebook.com/docs/graph-api/reference/user/permissions) | Profile only via `public_profile`. |
| [LinkedIn](https://learn.microsoft.com/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2) | OpenID Connect profile only via `openid profile`. No identity certification or private analytics. |

## Browser connection and sync

Use [FastAPI docs](http://127.0.0.1:8000/docs) or a same-origin browser
client. All paths in this section have prefix `/api/v1`.

1. Log in as an INFLUENCER, BRAND or AGENCY and send an authenticated
   `POST /social/{platform}/connect`. Open the returned `authorization_url`
   in the same browser. Do not share or log that URL.
2. The provider redirects to `GET /social/{platform}/callback`. A random
   HttpOnly SameSite=Lax cookie, provider name, ten-minute single-use
   Redis state and active application session bind the request. Starting
   a second flow for the same provider replaces the previous cookie.
   The API stores encrypted tokens after checking the authorized profile.
   The app starts the flow with `?browser=true` to return to
   `SOCIAL_RETURN_URL` with a status code. The development default is
   `http://127.0.0.1:5173/connect-accounts`. Set the production value to
   the HTTPS connections page. The default API flow retains its JSON response.
3. Check `GET /social/accounts` and `GET /social/sync-runs`. Creators see
   their own runs. Administrators can read operational status across
   accounts. Logs contain status, timing, account IDs and counts without
   credentials or response bodies.
4. Every five minutes ARQ schedules up to 500 due accounts. Successfully
   synced accounts become due again in six hours. Rate limits delay the next
   attempt by an hour. Other failures retry after 30 minutes. REAUTH_REQUIRED
   indicates the owner should reconnect. Missing metrics remain null.
   The owner can also use `POST /social/accounts/{id}/sync`. A 202 response
   indicates a queue request or a recent job. Check account timestamps
   for completion. Organization-owned accounts sync profile and authorized
   audience data separately. Their media never enters creator histories.
   The sync reads up to 50 recent YouTube uploads, 20 Instagram media items
   or 20 TikTok videos per pass. Older posts outside this window require a separate backfill.
5. `DELETE /social/accounts/{account_id}` clears both encrypted tokens,
   stored audience segments and profile details before attempting upstream
   revocation. If `provider_revocation` is UNCONFIRMED, remove the app from
   provider settings too. LinkedIn uses this manual step. Already-synced
   historical posts remain in the source-scoped database. Disconnected
   accounts disappear from the passport immediately. Graph pruning occurs
   on the next successful intelligence cycle.

## Privacy and the passport

Use `GET /creators/{creator_id}/passport` with a bearer token. PUBLIC profiles
show connected platform names, the strongest platform by largest reported
account follower count, post counts, aggregate public YouTube performance,
frozen topic IDs and counts, collaboration totals from original campaign
events and data freshness. The default PRIVATE profile is hidden from
non-owners without an active grant. Administrator status grants no special
access to private passport fields.

The creator can list their grants with `GET /privacy/consents`. Send
`POST /privacy/consents` with an active brand or agency user's
`grantee_org_id` and one `scope` per grant.

- PRIVATE_ANALYTICS adds up to 50 recent observations per platform,
  recent and previous ten-post view medians and standard deviations,
  and the most recent eligible Influencer Intel interval.
- AUDIENCE_DEMOGRAPHICS independently adds provider-supplied audience
  segments when available. A provider can suppress demographic reports.

The passport exposes `has_private_consent` for audience demographics and
`has_analytics_consent` for performance history and forecasts. The two are
independent. A brand or agency can request one scope per call through
`POST /creators/{creator_id}/consent-requests/{scope}`. The owner can
read pending requests at `GET /privacy/requests` and search by brand name
or exact organization UUID at `GET /privacy/organizations?q=...`.

Revoke an individual grant with `DELETE /privacy/consents/{consent_id}`.
Each request checks the authenticated viewer and current grants in PostgreSQL.
Revocation removes the corresponding fields on subsequent reads. Other
organizations and grants retain their own permissions. A creator can see
their own data. Responses use no-store. Revoking an organization grant
does not erase permitted platform aggregates.

The freshness indicator is a rule-based coverage label. No successful sync
means UNAVAILABLE. A stale or partially unsynced account lowers confidence
to LOW. With all accounts synced in the last day, 20 or more posts qualify
for HIGH and fewer qualify for MEDIUM. This label does not measure prediction
accuracy. A missing metric is never inferred from a different metric.

## Model boundary

Existing offline training accepts only DEMO_SEED and BENCHMARK_CSV.
The passport reads already assigned `posts.topic_id` values on linked
OAUTH_VERIFIED posts. It never assigns offline topics to a live creator.

A trusted production publisher may place a validated, calibrated Agent 2
result at `artifacts/influencer_intel/oauth_verified/{account_id}.json`
on the existing read-only API mount. Use
[LiveForecast](../backend/app/services/creator_passport.py), which extends
the Prompt 04 Forecast contract with OAUTH_VERIFIED provenance, CatBoost-CQR,
target coverage 0.8, metric, account ID, last post ID and timezone-aware
prediction time. The creator, account and most recent post must match.
The output must be at least as recent as connection and last sync, with no
future timestamp. Missing, stale or invalid output yields null for authorized
viewers. An authorized production model and tag publisher are still required
to populate these fields. There is no fallback to another source.

## Testing

With the local virtual environment activated and PostgreSQL and Redis running,
set `$env:RUN_INTEGRATION="1"` in PowerShell, then run
`pytest tests/backend/test_social.py`. Provider calls use HTTPX MockTransport
only in tests. The scratch database is removed after the test session.

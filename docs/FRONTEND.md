# Frontend foundation

Run the [local stack](../README.md) and open the [landing page](http://127.0.0.1:5173).
Visit [system status](http://127.0.0.1:5173/status) for the original service check.
Screens 01–25 are available according to the [screen matrix](RBAC_MATRIX.md).
See the [demo and audit guide](DEMO_RUNBOOK.md) for the competition walkthrough.

## Sign-in and onboarding

Use Get Started to choose a role. Direct links to registration can pass
`?role=BRAND` or `?role=INFLUENCER`. The server assigns the
role during registration. The account type selector cannot elevate an
existing user. Administrators use the internal CLI and the regular login.
Passwords require at least 12 characters. Enter a current authenticator
code if two-factor authentication is enabled. Recovery requests use the
existing stub, which sends no email in this environment.

Creators, brands and agencies can manage their own social accounts from
the connections page. Private creator analytics require a separate grant.
See [Social Connect](SOCIAL_CONNECT.md) for provider setup and callback URLs.
Set `VITE_SUPPORT_EMAIL` to a real support contact for the public contact page.
The terms and privacy copy needs review before production use.

### Optional Google sign-in

Leave `GOOGLE_LOGIN_CLIENT_ID` empty to disable the login button.
Configure a Google Identity Services **web** client with the exact browser
origin and set this public client ID in the root environment. Compose
passes the same ID as `VITE_GOOGLE_CLIENT_ID`. For a standalone Vite
process set that variable in its environment too. Rebuild the app containers.
Keep social platform credentials separate.

Sign in with your password and open Settings. Confirm your password
and choose the Google account you intend to link. One Google subject can
belong to one account. On subsequent visits, use Google from the login
screen. Enter a two-factor code first if enabled. Unlink in Settings to
disable this method. The backend checks a ten-minute single-use challenge,
the signed token and the stored subject. It never provisionally matches by
email or registers a user on Google login. See Google's
[Identity Services reference](https://developers.google.com/identity/gsi/web/reference/js-reference)
and [token verification guidance](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).

## Overview definitions

`GET /api/v1/overview` uses the signed-in user. No role or data source
parameter can override that scope. The business dashboard counts connected
accounts with active grants plus the brand's own connected accounts.
It counts distinct creators in campaign allocations. Admin counts span
active creators and connected accounts across the platform. Agency views
require assigned campaigns and active client agreements. Product counts
use the current TrustGate listing check. Spending shows budget allocated
to active or completed campaigns. There is no payment ledger. Tracked
conversions count direct purchases only. Topic surges and opportunities
come from the intelligence cycle. No demo report is substituted.

Creators see their connected accounts and open deliverables, observed views
for posts published in the selected window, and currently verified
opportunities. The daily chart omits dates without observations.
Settings, page navigation and JSON data use the session role. A direct
object URL additionally checks `GET /api/v1/screens/{number}?object_id=…`.
Individual APIs recheck access. Product review requires an independent administrator or provisioned verification officer.
Creator report responses include only the requesting creator's attribution.

## Intelligence screens

Sign in to open [Intelligence Center](http://127.0.0.1:5173/intelligence).
Select any of the six stages for its purpose and recorded outcome. Status
refreshes every 30 seconds and the public ad stream every minute. A partial
run can finish every stage even if a source is restricted.

In [Trend Explorer](http://127.0.0.1:5173/trends), search the frozen topic
labels, or narrow results by keyword category. The green dashed line covers
four forecast weeks. The shaded band spans the 80% interval. Compare a
week to observations four weeks earlier or open Weekly values for a table.
Demo Seed is the default. An admin can select Benchmark Mode when a separate
benchmark snapshot exists. Missing snapshots show an error for that source.

Brand, agency and admin users also have two research views.

- [Ad Intelligence](http://127.0.0.1:5173/ad-intelligence) compares ads
  first observed across two seven-day periods. The library has its own
  search, platform and category filters. Creatives without a supported
  preview retain a public link when available.
- [Knowledge Graph](http://127.0.0.1:5173/knowledge-graph) supports dragging,
  wheel zoom, arrow keys, plus/minus and Home to reset. Select a node on
  the canvas or tab to its directory entry and press Enter. Follow related
  nodes or expand neighbors. Escape closes the inspector. The directory
  replaces the canvas at widths of 760 pixels or less. Counts reflect
  the visible graph after filters. A partial graph is labeled.

## Creator network

Use [Creator Discovery](http://127.0.0.1:5173/creators) as a brand, agency or
administrator. Apply filters and select two or three creators on the same
page to compare. Creators can edit their own public details and choose
whether to publish a rate from [profile setup](http://127.0.0.1:5173/onboarding/profile).
Visibility defaults to private and publishing a price requires opting in.

Open a creator profile to inspect observed months, select a metric or step
through the Creator Time Machine. Counts of campaigns and brands use original
campaign events. View variation is the population standard deviation as a
percentage of the mean, with at least three public video observations and
a positive mean. Missing months are omitted.

Brands and agencies can request each scope from a public profile. Creators
can grant or revoke access under My passport. A request stays inside the app
and confers no access. A direct visit to a passport by a brand or agency
requires at least one active grant. The API rechecks scopes on every read.
Open passport pages refresh every 15 seconds.

In the [marketplace](http://127.0.0.1:5173/marketplace), open the product
passport before applying or requesting a sample. Agencies and admins can
inspect opportunities. Only a creator can act. Decline removes a listing
for that creator and is unavailable after applying or requesting a sample.

## Product TrustGate

Start at [Submit product](http://127.0.0.1:5173/products/submit).
Select the owning campaign when working as an agency. An administrator
submitting on behalf of a brand needs its UUID. Each document is assigned
the type selected when attaching it. Files are submitted on confirmation.
Unsaved form changes are lost on reload.

Use the [Verification Center](http://127.0.0.1:5173/trustgate/review)
to select a product and inspect each of the seven checks. Administrators and internally provisioned Agency employees
can record decisions on independent products and ask for missing evidence. Brands and active
partners can follow an open request in the history to send a response.
The public passport link opens without sign-in. Expand a reference to
inspect its document type and identifier.

Use [Product testing](http://127.0.0.1:5173/product-testing) after a
creator requests a marketplace sample. Brands and authorized agencies
accept and dispatch requests. Only the recipient can confirm receipt and
publish an independent review. Use the paid tab to inspect visible
campaign publications. See the [TrustGate guide](TRUSTGATE.md).

## Campaigns

Open [Campaign Studio](http://127.0.0.1:5173/campaigns/new) to create a
draft with a verified product or open a recent campaign. Review the
[live input requirements](CAMPAIGNS.md#live-input-contract) before planning.
Missing predictions keep the allocation unavailable.

- In the planner, edit the budget and choose **Recalculate Plan**. Compare
  two or three budgets without changing the saved plan. Select a creator
  to read the selection evidence. Only the owning brand can complete the
  review checklist, confirm the lock and separately activate the campaign.
- Open monitoring to review posts, confirm disclosure, copy links and check
  evidenced ripple chains. Creators enter from the dashboard and see their
  own assignments and attribution only.
- In the report, compare verified views to individual forecast intervals.
  Creator totals sum the bounds and have no guaranteed coverage. Direct
  purchases are separate from estimates. Open the counterfactual tab for
  hindsight comparisons when sufficient observations are available.

## Command center, administration and settings

The [command center](http://127.0.0.1:5173/ai-command-center) refreshes
every 30 seconds. The three model cards show the selected offline source.
The other cards show public connector runs and authorized workspace activity.
Expand history to see the latest sample outputs and any recorded prior runs.
File timestamps show publication times. The suffix on a model name identifies
the published snapshot. Select a date to compare forecasts for that origin.
Only administrators can request the official benchmark source.

In [Admin Operations](http://127.0.0.1:5173/admin/operations), check services
and connector configuration first. Optional Neo4j is marked off when using
the PostgreSQL repository. The retry button queues a currently failed social
sync or intelligence cycle. Rate limits and reauthorization still apply.
Review identity evidence independently from TrustGate. Changes to platform
roles are limited to unused non-admin profiles. A suspension ends sessions,
revokes analytics grants and hides a creator's profile. Restoring access does
not reinstate old grants. Use the CLI for administrator provisioning.

[Settings](http://127.0.0.1:5173/settings) retains profile editing in Account
and optional Google linking in Security and Connected Accounts. The private
display name and photo URL are separate from a creator's published profile.
Only brands and agencies see Team & Access. They can invite an existing
brand or agency, accept, assign a responsibility, or remove an invitation.
Team roles do not confer platform or client permissions. External notification
delivery and payment services are unconfigured. Personal AI preferences
do not override consent, safety, calibration or approval.

Data Management exports the displayed account information, recent login
and sync history, and support requests. Secrets and OAuth credentials are
excluded. A deletion request opens a ticket. Permanent deletion in Danger
Zone requires current credentials, an enabled second factor if applicable,
typed confirmation and a final dialog. Disconnect providers first.
If records have protected dependencies, use manual review. A request marked
resolved does not automatically delete data.

## Testing

Run `npm run test`, `npm run build`, `npm run lint` and `npm run format:check`
under `frontend`. Set `RUN_INTEGRATION=1` when Vite is serving port 5173
and the API is running. The integration tests verify health and distinguish
a missing session from a rejected origin. The API proxy must preserve Host.
Run `pytest tests/backend/test_screens.py tests/backend/test_google_login.py`
with the same flag and the database and Redis available.

## Landing photography

The [hero artwork](../frontend/public/images/creators.png) was generated with
the built-in imagegen tool. It depicts fictional creators and contains no
account data. CSS positions the three portraits independently. Final prompt

> Create a 3:2 landscape contact sheet containing EXACTLY THREE full-bleed separate photographic portraits across, 3 EQUAL WIDTH vertical panels, separated only by a perfectly straight cut at exactly 1/3 and 2/3, each portrait is tall 1:2 ratio. Each has its own setting. Full coverage edge to edge and corner to corner. NO frames, margins, gaps, graphic design, type, icons, logo, watermarks or text. Premium editorial lifestyle portraits of three charismatic adult social media creators. Each subject's face centered horizontally in their own panel about 33% down from the top, allow headroom above hair and show torsos below. Natural skin texture. LEFT THIRD: handsome stylish young adult South Asian tech podcast creator man in a black t-shirt with short wavy black hair, neat stubble, black over-ear headphones, speaking enthusiastically into a professional black podcast microphone positioned low at left, soft violet and indigo ambient studio lighting on blurred dark background. CENTER THIRD: magnetic candid smiling 25-year-old South Asian woman with beautiful dark brown long voluminous flowing wavy hair, wearing a bright tangerine-orange knitted sweater, small gold hoops. She faces the viewer, looking joyful with a lovely genuine bright smile, holding a compact black mirrorless camera with a lens in front of her chest as a lifestyle video creator, soft sunlit pale peach studio backdrop, bright editorial portrait, camera is below her chin. RIGHT THIRD: beautiful sporty Black female fitness creator in her late twenties with rich dark skin, sleek dark ponytail, wearing a pale mint green athletic tank and white over-ear headphones around her neck, smiling and looking slightly to the left, outdoors in a park in golden daylight with soft out of focus green foliage and bright sky. Vibrant modern commercial photography, natural realistic faces and hands. No extra people.

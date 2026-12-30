# Spend It Right · Project status

## Submission reproduction · 30 December 2026

- Run `python scripts/reproduce_results.py` from the root with Python 3.11+. The standard-library scorer checks [saved synthetic evidence](data/README.md) and writes regenerated metrics to ignored `output/reproduce/`. The [quickstart](README.md#quickstart-reproduce-main-results-1-command) also covers a full `--rebuild` with a pinned encoder and temporary model storage.
- Offline replay and the CPU rebuild with cached MiniLM each exited 0 with **39/39** rows matched. ARIMA precision was 0.6400, final history and draft coverage were 75.78% and 77.57%, and mixed Auditor F1 was 0.9479. All 20 stress budgets and 15 validation constraints passed. The full benchmark and separate tuning diagnostic use different candidate forecasts. Their ₹10 lakh plans selected 20 and 24 creators respectively.
- All 59 ML tests passed, including isolated replay, altered-prediction detection and source and allocation guards. Ruff lint and formatting passed. No known reproduction failure remains. Full retraining can vary with the numerical environment. The replay does not test the live app or reproduce staging payments.
- No official CSV or redistribution grant was supplied. Keep provider records and raw files local. Next, insert the demo video URL when supplied and confirm reviewers can access the private repository.

## Hosted demo · 30 December 2026

- All 179 Python tests passed with integration and Neo4j enabled, including a new shipment reset regression. All 84 frontend tests passed. TypeScript, Vite production build, ESLint, Ruff and the 512 MB local container import check passed. An intermittent campaign analytics test failed on an earlier run and passed in isolation and on both subsequent full runs.
- Published [Spend It Right](https://spend-it-right-ruddy.vercel.app) on the existing Vercel project and pinned it in GitHub About. The public homepage, login and dashboard routes returned HTTP 200. The compiled frontend uses the [Railway API](https://api-production-46d9f638.up.railway.app) in Singapore. [Swagger](https://api-production-46d9f638.up.railway.app/docs), [liveness](https://api-production-46d9f638.up.railway.app/health) and [Neon and Redis readiness](https://api-production-46d9f638.up.railway.app/api/v1/health) returned HTTP 200. The successful deployment logged one startup and no OOM or crash errors.
- Used the exact Vercel origin for credentialed CORS from the first deploy. The Copilot preflight returned 200 for Vercel and 400 for an unrelated origin. A temporary Brand login verified secure cross-site cookies, the demo overview, graph, trend forecasts and the access-denied SSE response. Logout returned 204. The stream check did not send campaign data to Groq.
- Migrated a separate Neon database to `011_internal_verifiers`. Read-only counts confirmed 15 users, 12 creator profiles, 13 synthetic social accounts, 771 demo posts, 6 products, 42 checks, 6 sample shipments, 2 campaigns and 8 demo ads. AuraDB holds 77 nodes and 299 edges in `spend-it-right-showcase-v1`. The 75 public RSS items are separate from demo post history. All 18 fictional evidence attachments passed hash validation and use the deployed encryption key.
- Corrected a fresh-seed shipment flush, a region conflict and a Railway restriction on Docker bind mounts. Keep `SIR_CLOUD_DEMO=1` limited to an intentional cloud seed process with the matching service encryption key. Routine API deployments do not reset data. Include only the four validated `DEMO_SEED.json` reports with the runtime sources in the private Railway upload. Git excludes the generated reports and credentials.
- Maintenance remains for future deployments. The Railway CLI reports that support for `railway.json` ends on 1 January 2027. Migrate the service configuration before the next deployment. Monitor free-tier usage and cold starts. Third-party cookie blocking can affect refresh across these two domains.

## Illustrated PDF · 30 December 2026

- Created the [24-page A4 technical report](docs/SPEND_IT_RIGHT_REPORT.md) from the Markdown edition. It includes six saved screenshots, vector diagrams and charts, a linked contents page and a repository index. No application code changed.
- Reviewed all rendered pages and corrected the permissions table overflow. Automated checks verified 80 text and table blocks, six embedded screenshots, 24 bookmarks and 125 internal links. No known layout defects remain.
- The archived landing page predates the registration restriction. The planner screenshot uses a different candidate pool from the rehearsal. Both captions explain the differences. Refresh these images and the diagnostic tables for the next edition when matching captures and official results are available.

## Technical project report · 30 December 2026

- Added the [technical report](docs/SPEND_IT_RIGHT_REPORT.md) with two Mermaid diagrams and a walkthrough of all 25 screens. It separates synthetic validation, demo benchmarks, loopback staging and external acceptance. No runtime behavior changed.
- The draft audit checked 64 local references, the four-role route matrix, numeric tables, test records and requested wording. The report uses recorded application results. No new application or provider run was needed.
- Mid-tier undercoverage, sparse spike detection and the offline oracle’s advantage remain open. Preserve the synthetic diagnostics before evaluating the official CSV. Provider approvals and merchant checkout validation are still pending.

## Application commit readiness · 30 December 2026

- All 175 Python tests passed with integration and Neo4j enabled. All 84 frontend tests passed. Ruff, ESLint, Prettier, the frontend production build, Compose configuration and Git whitespace checks passed. The candidate file scan found no live secrets or generated build artifacts.
- No failing application checks. The demo backend uses `spend_it_right_demo` at `011_internal_verifiers`. The separate host database `spend_it_right` remains at `010_operations`. With PostgreSQL running, run `.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head` before using that database with the updated backend. The checks left the application databases at their existing revisions and returned the test services to their stopped state.
- Local and remote main matched at `a6dd3d6`. Nothing was staged, committed or pushed. Next, stage the application changes including the new migration `backend/migrations/versions/011_internal_verifiers.py` and test helper `tests/backend/accounts.py`. Keep recording work separate.

## Demo close-ups · 30 December 2026

- **Completed.** The recording director now zooms in on the Trend Explorer forecast, Knowledge Graph canvas and topic node, Spending Planner slider, TrustGate final decision panel and AI Copilot. CSS transforms ease in over 420 ms, hold at 1.35× for about 2.5 seconds and ease back over 420 ms. Controls remain interactive. The camera adjusts near viewport edges to keep the target visible.
- **Scope.** The effect runs only in the director’s Chromium session. The website and recovered MP4 are unchanged. Reduced motion disables the effect. Use `--no-zoom` with `--recordly` when using Recordly’s camera effects, or with `--auto-mp4` or `--dry-run` to disable close-ups.
- **Verification.** All 22 dry-run scenes across four roles and all five recorder tests passed locally. Chromium checked magnification, timing, centered alignment, slider input, chapter label stability, Copilot bounds, cleanup after an interruption and reduced motion. Python compilation and Ruff passed. No live Copilot message was sent.
- **Pending.** No known failures in local checks. A new capture is needed to show the transitions in an exported video. Offline muxing reuses existing frames. The recovered video remains the current export per the local-only verification request.

## Demo video recovery · 29 December 2026

- **Recovered.** `python scripts/record_demo_tour.py --mux-only` exited 0 and produced `demo_output/spend_it_right_full_demo.mp4` from the original 1920×1080 WebM, 22 matching cached narration clips and word timings. FFprobe reported 296.567 seconds, H.264 video, AAC audio and selectable subtitles. FFmpeg decoded the entire video and audio without errors. The original WebM and MP3s remain intact.
- **Root cause and fix.** Calling `page.video.path()` after the Playwright event loop stopped reproduced the reported error. The director now retains the video handle, saves the scene timings, closes the browser context, resolves the path while Playwright is running and then closes the browser. Failures report the stage and redact sensitive details. The MP4 is verified before replacing an existing export.
- **Recovery runbook.** Run `python scripts/record_demo_tour.py --mux-only` from the repository root to use the newest available capture, or add `--webm "path/to/capture.webm"` to select one. This does not sign in, call Copilot or synthesize audio. New captures store `capture.json` alongside the WebM. The original run lacked saved scene timings, so recovery reconstructed them from 296.544 seconds of narration against a 296.640-second recording. Legacy recovery rejects a mismatch of one second or more.
- **Verification.** All 22 dry-run scenes and all four sign-ins and logouts passed. The Agency chapter recognizes the existing demo review and accepted sample without duplicating those actions. All four local recorder tests passed via `python -m unittest -v scripts.test_record_demo_tour`, including a real temporary Chromium recording and offline export. Python compilation and Ruff checks passed.
- **Limitations and next step.** A new live `--auto-mp4` run was blocked by automatic approval review because of authenticated context sent to Groq and demo state changes. The user chose local verification only. A fresh full live exit code remains unverified. The recovered export is ready for playback. Use offline recovery if another export is needed.

## Four-role demo director · 29 December 2026

- **Completed.** The public intro and all four role chapters are mandatory in `scripts/demo_storyboard.json` and `scripts/record_demo_tour.py`. The director checks real browser logins, email, role, Demo Seed provenance, routes, controls and logout. It rejects missing chapters, login names or credentials. The four marked local demo passwords were rotated together with permission. The shared value lives only in ignored `backend/.env`. No sample records were reseeded.
- **Verified.** `python scripts/record_demo_tour.py --dry-run` passed all 22 scenes. The app returned BRAND for brand.demo, AGENCY for agency.demo, INFLUENCER for creator.demo and ADMIN for admin.master, all at `@spenditright.example`. No headless demo sessions remained. Backend and ML passed 175 tests. Frontend passed 84 with integration enabled. Python compilation, Ruff, missing-credential and missing-chapter checks passed.
- **Walkthrough decisions.** Marketplace appears in the creator chapter. The graph follows PulseCast through real demo posts and a shared topic. The headset planner recalculates from ₹10,00,000 to ₹6,00,000 and cancels the approval dialog. The dry run opens Copilot without sending a prompt and checks review, sample and consent controls without saving changes.
- **Media checks.** Edge TTS generated 22 tracks. The narration preview under `demo_output/narration_preview/` totals 296.544 seconds with 84 ordered subtitle cues. A temporary public clip verified 1920×1080 H.264, AAC and embedded subtitles. All media stays under ignored `demo_output/`. Actual recording timings include browser waits.
- **Runbook.** From the project root, use Python with `python -m pip install -r scripts/requirements-demo.txt`, `python -m playwright install chromium` and FFmpeg with FFprobe. Start the seeded demo stack at `http://127.0.0.1:5173`. Run `python scripts/record_demo_tour.py --dry-run` before capture. Choose `python scripts/record_demo_tour.py --auto-mp4` or `python scripts/record_demo_tour.py --recordly`. Append `--no-tags` to hide chapter tags.
- **Pending and known limits.** No outstanding dry-run failures. Full capture and Recordly playback remain untested. Recording sends a live Copilot question, changes the pending keyboard certification to Not Completed, accepts the headset sample and revokes then restores an existing demo audience grant. Repeating a capture requires those starting conditions again. Edge TTS connectivity was intermittent and retries succeeded. Next, run the chosen capture mode and review the resulting timing and consent restoration.

## Landing page card alignment · 29 December 2026

- Restored the three-column desktop layout for Intelligence Stack and Platform Modules. Signup has its own two-column rule. The existing mobile breakpoint still stacks cards.
- Verified identical widths and top positions for all three Intelligence Stack cards in the running browser. All 84 frontend tests, the production build and stylesheet formatting passed. No known issues or pending work for this layout. Next, include a desktop row check when changing shared grid styles.

## Internal verification officers · 29 December 2026

- **Completed.** AGENCY is an **Internal Company Verification & Campaign Officer**. Public registration and role selection offer only Brand and Creator. Attempts to register as Agency or Admin return 403. Screen 24 under **Users → Provision Company Verifier / Agency** creates a new employee, records the administrator in the audit log and lists provisioned staff. The standard role editor cannot grant internal roles.
- **Review policy.** Screen 16 gives active, provisioned officers and administrators access to the seven checks, document requests and final decisions for independent products. PostgreSQL and the service enforce separation of duties for submitters, owning brands, accepted brand team members and evidence uploaders. New immutable events preserve the actor ID, role and timestamp. Brands see their own status and requests. Legacy Agency accounts retain scoped client workflows without review authority.
- **Local rollout.** Applied `011_internal_verifiers` to `spend_it_right_demo` and refreshed the backend, workers and frontend. No demo password was rotated. The demo-only login alias `agency.demo@spenditright.local` uses the existing `agency.demo@spenditright.example` account. The migration recovers submitters from existing submission events. Only the marked demo officer is automatically provisioned.
- **Verification.** All 175 pytest cases passed with integration and Neo4j enabled. All 84 Vitest cases passed across 15 files with integration enabled. No skips or failures. TypeScript, ESLint, Prettier, Vite production build, Ruff, migration round trips and Alembic schema checks passed. A populated disposable database confirmed submitter recovery and direct database rejection of conflicted or unprovisioned reviewers. Live checks on all four local roles confirmed the staff directory and headset review permissions. All temporary sessions were revoked and rejected on reuse.
- **Known limitations and next task.** No known failing checks. Temporary passwords use the normal password flow. Staff should change them in Settings after signing in. Historical events retain their original metadata. Before rollout elsewhere, apply the migration, review legacy accounts and provision individual officers through Screen 24. The [RBAC matrix](docs/RBAC_MATRIX.md) supersedes earlier references to public Agency signup and Admin-only product decisions.

## Staging validation · 29 December 2026

1. **Held-out diagnostics completed. Official CSV pending.** [Markdown report](docs/VALIDATION_DIAGNOSTICS.md) and [JSON](docs/VALIDATION_DIAGNOSTICS.json) record `SYNTHETIC_VALIDATION`. Reproduce with `python ml_engine/scripts/evaluate_validation_suite.py`. The CPU run fitted TF-IDF/SVD on TRAIN, calibrated with 1,111 early TUNING observations and evaluated history-only coverage on 1,116 later ones. FINAL_TEST stayed sealed. Tier calibration brought Nano inside the band at 84.71%. Mid improved to 73.12% but remained below target. Macro had no observations. Topic calibration was inconsistent. Baseline spike recall was 79.17%, with nine two-post misses and one single-post miss. Gap and drift recall were 100% on 48 paired trials each. The candidate threshold improved overall F1 from 93.38% to 93.99% and reduced false positives from 6.25% to 4.17%, but lowered spike recall to 77.08%. Retained existing settings. All 15 plan checks passed across three budgets. The same constraints held for the oracles. Observed regret was 85.37%, 71.93% and 61.10% at ₹2,00,000, ₹6,00,000 and ₹10,00,000, respectively. The oracle knows future availability and missing slots count as zero.
2. **OAuth code and vault preflight verified. External approval pending.** Run `python backend/scripts/check_oauth_readiness.py`. Temporary local credentials exercised all three authorization URLs and callbacks, including cookie mismatch, tampered state and replay rejection using an in-memory one-use store. YouTube S256 challenge and outgoing verifier matched. Instagram and TikTok adapters use state without PKCE. The AES-256-GCM vault round-tripped both tokens. No provider request or secret output. All three providers currently report `NOT_CONFIGURED` and disabled, with loopback callbacks. Register HTTPS callbacks, obtain Meta Advanced Access, Google production OAuth verification and TikTok approval, configure approved credentials and confirm real grants in the provider sandboxes.
3. **Trusted model publication and signed merchant conversion delivery — COMPLETED & VERIFIED IN STAGING.** Run `python backend/scripts/validate_staging_delivery.py`. The runner uses a loopback Uvicorn instance of the real FastAPI app, a newly migrated disposable PostgreSQL database, synthetic data and temporary keys. It registers publication routes only on that instance. The producer pins a SHA-256 manifest of three native CatBoost models. Corrupted artifact and inactive inference returned 409. Brand, Agency and Influencer promotion each returned 403. Admin promotion returned 200, wrote one matching audit row and served two matching predictions from the promoted version. The first launch exposed a dependency declaration error and an intermediate Windows shutdown raised a socket warning. Both were fixed before the clean rerun.

The signed purchase with promo code and matching UTM returned 200 and persisted one `TRACKED_DIRECT` event for ₹1,234.56. There was no estimated purchase. Tampered bytes and an expired timestamp returned 401. Wrong UTM and conflicting reuse of an event ID returned 409. Exact replay returned 200 with `duplicate=true` and no additional revenue. View-based regret remained 3.8462% before and after the purchase, as expected. The optional UTM object is backward compatible. No migration, production promotion endpoint or permission change was required. The in-memory active version ends with the staging process. External production publication and merchant checkout still require separate acceptance.

**Verification.** 171 pytest tests passed, zero failures, errors or skips, with PostgreSQL, Redis and Neo4j integration enabled. All 78 Vitest tests passed in 15 files. TypeScript, Vite production build, Ruff checks and formatting passed. All 79 README relative references resolved and the local credential and key-pattern scans found no matches. Joblib used logical CPU count after Windows physical-core detection was unavailable. This warning did not prevent evaluation.

**Next task.** Preserve the synthetic reports before replacing them. When the competition CSV arrives, run `python ml_engine/scripts/evaluate_validation_suite.py --csv data/raw/competition.csv` from the repository root. Review the subgroup gaps and repeat against independently collected histories before changing production settings.

## Demo showcase and recording reset

- Added [the standalone seeder](backend/scripts/seed_demo_showcase.py), model and workspace helpers, demo-only readers and [six locally bundled illustrative photos](frontend/public/demo-products/CREDITS.md). No migration, permission change, test replacement or API contract change. The seeder requires a loopback PostgreSQL URL, the dedicated `spend_it_right_demo` database, `DEMO_SEED` scope and all four previously provisioned identities. No passwords changed. Social sync examples have no OAuth credentials. Audience and prediction access still depend on consent.
- From the project root, use the existing virtual environment, provisioned demo database, generated synthetic CSV, matching frozen topics, Influencer Intel model and demo reports for Trend Scout, Campaign Auditor and the planner. Start the app with `docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --build --wait`. Open [the local site](http://127.0.0.1:5173/).
- Before recording run `.\.venv\Scripts\python.exe backend/scripts/seed_demo_showcase.py --reset-demo`. It restores the seeded product checks, sample stages, demo grants and unapproved Q1 draft. It preserves immutable decisions, audit history and the completed Winter simulation. Refresh open tabs after a reset. Run `.\.venv\Scripts\python.exe backend/scripts/seed_demo_showcase.py --live-fetch` for a refresh without resetting the rehearsal. Public fetch is on by default, with a five-second timeout per concurrent request. Use `--no-live-fetch` offline. The dedicated demo projection is refreshed on command so the scheduled live worker cannot replace it.
- Rehearsal sequence: inspect KeyCraft as Admin, accept Mira's headset sample as Agency, compare the unpaid microphone reviews with paid posts as Creator, then open Campaign Studio as Brand. Recalculate Q1 from ₹10,00,000 to ₹6,00,000 and review the approval checklist. Approval locks a rehearsal only. Open the completed Winter report for attribution, ripple links, counterfactuals and autopsy. No activation or money movement occurs.
- Verified 12 creators, 13 simulated social accounts, 771 demo posts, 48 consent records, 6 products, 42 checks and 18 illustrative evidence documents. Three products qualify for Marketplace, two await human review and one is rejected. Six shipments cover five stages with two tested samples, two unpaid reviews and 19 separate promotional posts. Eight simulated ads expose no private spend. Chair coordination is an agency engagement pending review, as unverified products cannot launch campaigns. The requested creator prices are custom rates. The official competition price schedule is unchanged.
- Live refresh observed 60 videos from four of five requested public YouTube channels in the last run, with 10 title matches. Earlier runs returned 75. Public observations remain separate from the 60 frozen demo forecasts, six matching catalog links and five growth alerts. All six cycle stages completed. Both PostgreSQL and the separate Neo4j namespace held 77 nodes and 299 edges using existing relationship types. The Brand graph view added a derived conversion node and edge.
- Actual model checks on synthetic inputs flagged Kabir Arena for a spike and Zoya Tech for a gap and recent topic shift. Mira's 80% interval was 28,709–32,826 views with median 31,547. OR-Tools allocated ₹9,98,000 across 10 creators and ₹5,99,000 across 8 with all five constraints satisfied. Both excluded the two flagged histories. A rolled-back approval test confirmed that live activation was blocked and the original Q1 draft remained intact.
- The fictional Winter campaign produced 441 simulated clicks, 33 purchases, ₹1,15,467 simulated revenue, nine ripple links, 16 fatigue placements, 16 collaboration pairs, five autopsy findings and a hindsight regret ratio of 0.00651. The initial audience fixtures had too much overlap for any pairs. The revised synthetic distributions exercise the existing overlap threshold.
- Final validation passed all 166 Python tests with integration and Neo4j enabled, zero skips, 78 Vitest tests across 15 files, TypeScript, Vite production build, ESLint and Ruff. Authenticated local API checks covered all four roles and six image URLs (HTTP 200). Chrome checked 11 pages at 1440 × 900 with no broken images, page errors or horizontal overflow. Temporary verification sessions were revoked. Counts across 19 tables were unchanged after both reset and refresh.
- Known limits and next check: feed availability varies, and the synthetic timeline is anchored to first setup. Public videos do not retrain the models. Review the dates and refresh before recording. Remaining visual coverage includes mobile and screens outside the 11-page Chrome pass.

## Flagship README and demo gallery

- Published locally in the [README](README.md) a setup and evaluation runbook, two architecture diagrams, the full permission matrix, the planner objective and constraints, and a scorecard with limitations. Added a [1200 × 420 SVG banner](docs/assets/hero-banner.svg) and [six 1440 × 900 browser captures](docs/assets/screenshots/). No application behavior or permissions changed.
- The gallery uses synthetic Trend Scout data and an isolated Gaming Headset test database. The campaign screenshots and the 320-creator benchmark represent different runs. No official competition results, private spend, merchant revenue or product certifications are claimed.
- The full Python run passed 161 tests with PostgreSQL, Redis and Neo4j enabled and zero skips. All 78 Vitest tests passed across 15 files with integration enabled. TypeScript and the production build passed. The saved MiniLM and OR-Tools audit passed its gates without retraining. Subgroup coverage, spike recall and hindsight regret remain open concerns.
- Documentation checks passed for 72 internal references, all 25 permission rows, two Mermaid diagrams in light and dark themes, seven math expressions, all seven local images and 17 Shields.io badges. Visual review and credential checks found no exposed passwords or API keys in the publication files.
- No new application bug identified. The repository has no license file. Next steps are to review and publish the documentation, decide on licensing, and run a separate evaluation once the official dataset is available.

## Repository publication audit

- Reviewed the initial commit and 520 project files before staging. Credential-pattern checks and comparison against local secret values found no live keys or database credentials. The root `.env.example` contains placeholders. Local environments, installed dependencies, generated datasets, model weights and builds stay outside Git.
- Verified the ignore rules for local environments and build outputs. All eight setup and ML import tests passed. No publication-related application bug was found. The earlier recommendation to rotate the shared provider key still applies.
- The publication sequence groups documentation and configuration, ML, the backend, workers, the frontend, then the shared tests, CI and helper files. The final check is to compare the local `main` commit with GitHub's `main` and review the resulting CI run.

## Creator Settings · Consent Manager search

- Fixed the collapsed “Brand or org ID” field. The shared search label now places the icon and input on a grid. Available width determines whether the scope selector fits alongside it. Settings hides the decorative icon on small phones. The left navigation and consent controls are unchanged.
- All 78 frontend tests passed with integration enabled. Prettier, TypeScript, production build and the rebuilt demo's health check passed. Browser layout assertions on the isolated Consent Manager with production CSS confirmed the full search text fits at 1903, 768 and 375 px.
- No known remaining layout issue. The active session was a Brand, so the layout check used the creator component in isolation. No grants were changed. The next optional check is a live organization lookup in a creator session.

## Copilot recovery · Brand Trend Explorer

- Updated the backend stream reader to accept terminal stop events, ignore empty metadata and keep partial answers. A temporary failure before visible text triggers one regular Groq completion within the same 55-second deadline. Requests that return HTTP 429 or an access denial are never automatically repeated. Logs record failure categories and stream state without prompts, answers, keys or raw provider errors.
- Added a Trend Explorer walkthrough for the topic filters, observed and forecast lines, shaded 80% interval and comparison controls. Existing permissions and data-source checks remain in place. No new dependencies.
- Verified “Explain this page” at `/trends` with an isolated Brand registration and login. The authenticated FastAPI endpoint and live Groq call returned HTTP 200 with a completed answer. The rebuilt demo backend also completed a live stream with 248 visible chunks using only the synthetic Trend Scout summary. The website health check reported healthy PostgreSQL and Redis. Backend Copilot and Trend Scout API tests passed 24/24 with integration enabled. Frontend Foundation tests passed 14/14. Ruff lint and formatting passed.
- The original intermittent failure did not recur during testing. Previous logs lacked the provider failure category. The retry paths were tested with isolated HTTP fixtures. Generated explanations can still overstate which topics are available in other modes. Use the actual page for permissions and forecast figures. If the problem recurs, check the new sanitized Copilot failure category at the time of the request. Rotate the previously shared key using the local setup instructions below.

## Local sign-in recovery

- Docker Desktop was stopped. All project containers had exited and ports 5173 and 8000 were unreachable. Started Docker Desktop and restored the existing demo stack with its original database. All four demo accounts were active. No passwords or account settings changed.
- On Windows, double-click [Start-Demo.cmd](Start-Demo.cmd) to start Docker Desktop, bring up the demo services and open sign-in after the proxied health check passes. Run `.\Start-Demo.cmd --check` without opening a browser. The demo Compose overlay now waits for backend health before starting the frontend. Windows startup settings are unchanged.
- The launcher check passed. The login page and proxied health endpoint returned HTTP 200. A nonexistent test identity received the expected HTTP 401. All 18 backend authentication and health tests and 14 frontend foundation tests passed with integration tests enabled.
- No known service outage remains. Successful sign-ins were tested with isolated accounts. The user's personal sign-in remains unverified. If the error recurs while the service is healthy, the next step is to check the status of the failing login or profile request.

## Screens 05–25 · Floating Groq Copilot

**Delivered.** The authenticated route guard mounts a compact chat window on permitted screens, including signed-in visits to the standalone Product Trust Passport. Signed-out pages, onboarding and denied routes have no chat window. The mobile sheet and desktop window support quick prompts, streamed text, Stop, Clear, Escape, Enter and Shift+Enter. Chat is held in memory, scoped to the user and current page, and cleared when the route changes.

**Architecture and privacy.** The backend exposes authenticated `GET /api/v1/copilot/status` and `POST /api/v1/copilot/stream`. It uses the existing HTTPX dependency, JWT sessions, screen matrix, scoped database session and object permission checks. Page-specific summaries include dashboard totals or personal work, sync status, source-specific Trend Scout topics, owner passport aggregates, product and sample status, and permitted campaign allocations or assigned deliverables. Other pages provide role and page guidance. The client submits a message, up to eight history entries, route and optional entity ID. Groq receives the conversation and server-selected context when a user sends a message. No model actions, approvals or spend controls were added. Treat generated text as explanatory and verify figures against the source panels.

**Local setup.** Keep `GROQ_API_KEY` and `GROQ_MODEL` in the ignored `backend/.env` only. The model defaults to `openai/gpt-oss-20b` and supports an explicit `openai/gpt-oss-120b` selection. Compose reads the optional file only for the backend. After rotating the key, run `docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --no-deps --force-recreate --wait backend` for the local demo. Sign in and open AI Copilot at the bottom right. The green indicator means configured, not provider uptime.

**Verification.** Full pytest with integration and Neo4j enabled passed 147/147. Vitest with integration enabled passed 78/78 in 15 files. TypeScript, ESLint, Prettier, production build, Ruff lint and Ruff formatting passed. The initial mock session lacked source metadata and caused four failures. Adding its explicit demo source resolved the failures and warnings on the full run. Chrome checked the configured desktop window and 375 px mobile sheet for Brand and Influencer, minimization and denied-route hiding. The backend and frontend were rebuilt and local service health passed. The key was absent from frontend source, tests and build output.

**Initial verification.** Groq's model list returned HTTP 200 and contained the configured model. Streaming, cancellation, refusals, missing credentials, timeouts and upstream failures were exercised with isolated test fixtures. Automatic approval review blocked the original authenticated workspace request. The subsequent user-requested live check used isolated Brand credentials and synthetic topics as documented above.

## Screens 05–25 · Authenticated layout audit

The frontend now uses shared 12-column rows at 1024 px and above. Paired panels stack on narrower screens. A lone panel takes the available width when permissions hide its neighbor. Long lists scroll inside their cards. Settings keeps its left navigation at every width. The layout uses existing CSS and React components with no new packages, API changes or changes to permission policy.

| Screen | Layout work |
| --- | --- |
| 05 Overview | Paired chart, activity and notification rows with bounded feeds |
| 06 Intelligence Center | Collection sources beside topics and posts, then account health beside permitted ad activity |
| 07 Trend Explorer | Full-height topic rail, compact creator grid and source, category and eligibility footer |
| 08 Ad Intelligence | Wrapping ad cards fill each row |
| 09 Knowledge Graph | Framed graph and node directory with aligned edges and a scrollable index |
| 10 Creator Discovery | Result cards share the space in each row |
| 11 Creator Profile | Timeline beside platforms, collaborations beside permitted passport access |
| 12 Social Connections | Responsive provider rows with consistent spacing |
| 13 Creator Data Passport | Bordered metrics beside audience insights, private analytics beside owner consent controls |
| 14 Marketplace | Verified opportunity cards fill partial rows |
| 15 Product Submission | Full-width form with compact summary below |
| 16 Verification Center | Paired evidence, assistant, review and decision panels. Full-width history for administrators and read-only responses without details |
| 17 Trust Passport | Aligned checks and claims with bounded lists and full-width reviews |
| 18 Product Testing | Sample and eligibility records, conditional dispatch checklist, collapsible issue reporting and full-width review form and feeds |
| 19 Campaign Studio | Brief beside distribution and budget, saved campaigns beside launch notes |
| 20 Spending Planner | Alternatives beside risks, full-width sensitivity and wrapping simulation rows |
| 21 Monitoring | Bounded deliverable and tracking panels |
| 22 Attribution | Paired scenario and regret cards, separate allocation results and bounded follow-up insights |
| 23 AI Command Center | Responsive agent grid with bounded histories and alerts |
| 24 Admin Operations | Flexible integration cards and bounded tables |
| 25 Settings | Aligned form width and spacing beside the persistent left menu |

**Verification.** With `RUN_INTEGRATION=1`, `npm run test` passed 76/76 tests in 15 files, including five new role and receipt checks. `npx tsc --noEmit`, `npm run lint`, `npm run format:check` and `npm run build` passed. One earlier proxy test lost its socket during the frontend container restart. The full rerun passed after the service was healthy. PostgreSQL and Redis health checks passed.

Headless Chrome checked 56 permitted role and route combinations across 1440, 768 and 375 px (168 views) on the local DEMO_SEED frontend. No page overflow, mismatched paired row edges, browser exceptions or tested role regressions were observed. The four demo roles retained their expected ad and reviewer controls. No campaign was activated or modified.

**Known limitations and next task.** No outstanding failures in the checks above. The available campaign is a draft. Repeat the visual check with authorized active and completed campaign histories to verify populated deliverables, attribution and counterfactual results. Physical-device checks remain pending.

## Screen 25 · Settings navigation

- Updated `frontend/src/styles/operations.css` so the section menu stays in one column on the left beside the form at all widths. Phone layouts use a narrower column and tighter padding. No permission or form changes.
- Rebuilt the demo frontend. Chrome checked every Brand and Creator section at 1440, 847, 768, 560 and 375 px. The menu remained on the left with no horizontal overflow. All 71 frontend tests, formatting and the production build passed.
- No known layout blockers. Physical phone checks remain for the next device pass.

## Screen 25 · Settings header

- The workspace header now reads “Settings” using the existing navigation label. The role matrix, permissions and settings sections are unchanged.
- Added a header assertion for all four roles in `Operations.test.tsx`. All 71 frontend tests, lint on both changed files and the production build passed. Confirmed the updated component is served by the local demo frontend.
- No known issues or pending work for this change. Next step is the scheduled four-role walkthrough.

## Local role demos · 27 December 2026

- Provisioned `brand.demo`, `creator.demo`, `agency.demo` and `admin.master` at `@spenditright.example`. The login validator rejects reserved `.local` addresses. All four use normal Argon2id authentication with independent salts. The CLI reuses internal administrator provisioning. No public registration, role or sign-in exceptions were added.
- The [seed script](backend/scripts/seed_demo_accounts.py) creates and migrates only the local `spend_it_right_demo` database. The [Compose overlay](docker-compose.demo.yml) uses Redis database 14, PostgreSQL graph storage, no social or ad API keys and a Demo Seed workspace banner. The original database remained empty. No generated password is stored here or in application files.
- The Gaming Headset is a fictional `VERIFIED_WITH_LIMITATIONS` scenario. All seven checks are marked not completed, with no evidence documents, verified claims or live endorsements. The ₹10,00,000 campaign is a draft with no approval or spend. One agency engagement, shortlisted application and requested sample link the three profiles. The creator passport contains six synthetic posts without social connections, audience data or predictions.
- To restart demo mode from the repo root, run `docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --build --wait`. To rotate the password and verify all four logins, run `.\.venv\Scripts\python.exe -m backend.scripts.seed_demo_accounts --verify --show-password` in a private PowerShell terminal. The command generates a new password when `DEMO_MASTER_PASSWORD` is unset. A supplied password is never echoed. Switching to `docker compose up -d --wait` restores normal mode. Do not reuse demo credentials elsewhere.
- Verified the final password through login followed by `/users/me`, profile, dashboard and role-specific APIs. Repeated runs retained four users and one campaign. Rotation revoked the old sessions and verification signed out. Chrome verified all dashboards, both campaign views, creator passport and marketplace, and Admin screens 16 and 24. A first browser check selected a hidden dropdown option. The corrected check targeted the visible product and counted seven checks.
- Backend checks passed for 47 authentication and related regressions, 3 new provisioning tests and 26 additional agent, benchmark, intelligence and planner API tests. The optional Neo4j integration test was skipped because the graph profile was off. Ruff, frontend tests, lint, Prettier, TypeScript and production build passed.
- No known account blockers. Demo credentials are for local use only. Live OAuth, real product review and spending approval remain separate manual workflows. Next step is the four-role walkthrough at [local sign-in](http://127.0.0.1:5173/login).

## Canyon error pages · 27 December 2026

- Ported the supplied SVG, 29 cacti, seven parallax depths, blur and text styling to `frontend/src/components/ui/404.tsx`. React Router handles navigation. Local Fontsource packages pin Pridi and Montserrat at 5.3.1. The search action opens a role-filtered page finder. Reduced motion disables parallax.
- Unmatched addresses show [404](http://127.0.0.1:5173/404). Dedicated routes cover 401, 403, 429, [500](http://127.0.0.1:5173/500) and 503. Existing access checks still run before protected content. A React boundary handles rendering failures, uncaught browser errors and unhandled promise rejections after startup. Primary page failures such as session, dashboard, profile and campaign loading offer retry. Escape restores the inline retry control. Recoverable form, widget and status checks keep their own feedback.
- The initial test run caught a missing dashboard alert role and retry label. Restored both and reran the unmodified dashboard test. All 71 tests across 15 files passed with local integration enabled. TypeScript, lint, formatting and production build passed. Rebuilt the Docker frontend and verified local API, PostgreSQL and Redis health.
- Chrome checks at 1440, 768 and 375 px passed for layout, loaded fonts, parallax, page search, access denial, runtime recovery and high contrast. The browser harness in `.cache/ui-check/canyon.cjs` accounts for integer mouse coordinates on odd-width screens.
- Known limits include cropping of the large background digits on narrow screens and low contrast where the supplied gray copy overlaps gray numerals. The system increased-contrast preference enables white text on a solid dark panel. React cannot display this screen if the initial application bundle fails to load. Next check is Safari and physical mobile accessibility.

## Screen 01 · SVG opening intro · 27 December 2026

- Added `frontend/src/components/landing/IntroSplash.tsx`, `intro.css` alongside it and a landing-only mount in `frontend/src/modules/Landing.tsx`. Twelve custom vector letters draw together for 1.35 seconds, hold for 250 ms, snap to white and yellow for 250 ms and slide up over 550 ms. Normalized SVG path lengths keep the outlines independent of font loading. No new packages.
- The modal keeps focus on Skip and restores scroll settings when dismissed. Click anywhere or press Escape to start the wipe. Reduced motion bypasses playback, including replays. Completion or skip sets `sir_intro_seen=1` in session storage. If storage is blocked the fallback lasts until the document reloads.
- For the demo, open [Replay intro](http://127.0.0.1:5173/?replayIntro=1). The page removes the replay flag while retaining other parameters and the URL fragment. Other routes and ordinary Vitest page renders bypass the intro.
- Added eight checks in `frontend/tests/unit/IntroSplash.test.tsx`. All 64 tests across 14 files passed with local integration checks enabled. TypeScript, ESLint, Prettier and the production build passed. Rebuilt the local frontend container and confirmed healthy API, PostgreSQL and Redis responses after startup.
- Chrome automation in `.cache/ui-check/intro.cjs` verified tracing, hold, fill, curtain, focus, scroll restoration, session replay, skip controls, reduced motion and login exclusion at 1440, 768 and 375 px. No clipping, horizontal overflow or page errors. Framer Motion printed its expected development warning when the test enabled reduced motion.
- No known blockers. Physical device and Safari checks remain for the next release pass.

## Screen 01 · Rubber Spheres decoration · 27 December 2026

- Adapted the supplied Originkit Rubber Spheres for the yellow section above the homepage footer. The spheres flank the headline on larger screens and sit beneath Launch Platform on phones. Pointer movement repels them. The text and link remain accessible.
- Used the supplied collision physics and studio lighting with the site palette, omitting the Framer editor controls and external logo downloads. Three.js loads when the section comes into view. Rendering pauses offscreen and in background tabs. Reduced motion or unavailable WebGL uses a static local illustration.
- Updated `frontend/src/modules/Landing.tsx`, `frontend/src/styles/foundation.css`, `frontend/package.json` and its lockfile. Added `frontend/src/components/landing/RubberSpheres.tsx`, `rubberScene.ts` alongside it, and `frontend/tests/unit/RubberSpheres.test.tsx`. Pinned Three.js and its type definitions to 0.180.0.
- Docker Desktop was stopped during the first test run, causing both live integration checks to fail. Started the local services, rebuilt the frontend and confirmed the API, PostgreSQL and Redis were healthy. The rerun passed all 56 tests across 13 files. TypeScript, production build, lint and formatting passed. Chrome verified 3D rendering, no horizontal overflow, reduced-motion switching and navigation at desktop and mobile widths. The local browser harness is `.cache/ui-check/spheres.cjs`.
- No known blockers. The next release check is performance on physical mobile devices.

## Screen 01 · Homepage badge removal · 27 December 2026

- Removed the pink “3 ML Agents + TrustGate Live” badge from `frontend/src/modules/Landing.tsx` and its styles from `frontend/src/styles/foundation.css`. The headline and both hero actions remain unchanged. No dependency or architecture changes.
- Added a regression check in `frontend/tests/unit/Neo.test.tsx`. All 54 frontend tests, the production build and formatting checks passed. Verified the updated homepage module on port 5173 and the API health check after restart.
- No known issues or pending work for this change. Physical-device testing remains the next release check.

## Screen 01 · Originkit Dot Cursor · 27 December 2026

- Added the supplied cursor in `frontend/src/components/landing/DotCursor.tsx`, mounted it in `frontend/src/modules/Landing.tsx` and scoped its styles in `frontend/src/styles/foundation.css`. The mint dot has a thin black edge, a tapered cyan trail and a hover ring for links, buttons and FAQ controls.
- The canvas passes clicks through and stops drawing when idle. The native cursor remains available outside the landing page and when reduced motion or forced colors are active. Touch input does not activate the effect. No new dependencies.
- All 54 tests passed, including two new lifecycle tests in `frontend/tests/unit/DotCursor.test.tsx`. TypeScript, production build, lint and formatting passed. Chrome verified the dot, trail and fade, ring, accordion, sign-in cleanup, reduced motion and emulated mobile touch on the rebuilt site at port 5173. PostgreSQL and Redis passed the health check.
- No known blockers. The next release check remains physical-device testing.

## Screen 01 · Simplified engine panels · 27 December 2026

- Removed the descriptive paragraph and three feature tags from each expanded Scout, Intel, Audit and Plan panel in `frontend/src/components/landing/ExpandingEngineAccordion.tsx`. Removed their styles from `engine.css`. The existing heading now leads directly to the launch link. Photos, illustrative overlays, navigation and interactions remain unchanged.
- Extended `frontend/tests/unit/Engines.test.tsx` and the local Chrome harness to check the simplified layout. All 52 tests, TypeScript, production build, ESLint and Prettier passed. Chrome passed at 320, 375, 768, 1024 and 1440px, including hover, touch emulation and keyboard checks.
- Rebuilt the local frontend on port 5173 and verified the updated component and healthy API. No new dependencies, known bugs or pending work for this change. The next release check remains physical-device testing.

## Screen 01 · Expanding engine showcase · 27 December 2026

**Completed.** Select **Explore Platform** on the [homepage](http://127.0.0.1:5173/) to open the four-panel showcase between the tape and the existing Intelligence Stack. Scout, Intel, Audit and Plan start at 25% each. Hover previews a panel, click or tap pins it, and a second click closes it. Arrow keys switch panels. Escape resets the view. The 600px desktop frame uses a 55/15/15/15 split. Below 768px the panels stack vertically with a 73/9/9/9 split for readable controls. Reduced motion skips the animated reveals and spring.

**Decisions.** Framer Motion 12.43.0 matches motion-dom and uses stiffness 220 and damping 25. The initial version failed to build against a newer motion-dom export. The pinned version fixed the mismatch. The four supplied Unsplash photos load locally. The Intel photo depicts arcade machines and the Audit photo depicts a laptop workspace. Each overlay labels the brief's sample data as an illustrative example. No agent outputs, accounts, spend, or verification records are created. Intel explains calibrated coverage without promising an individual outcome. Only the open Plan panel displays the example budget.

**Navigation.** Signed-out visitors sign in before launching. The selected engine resolves to a fixed internal route. Brand and agency destinations are Trend Explorer, Creator Discovery, the Campaign Auditor benchmark in AI Command Center, and Campaign Studio. Creators get Trend Explorer, their own passport, Intelligence Center and Marketplace respectively. Existing login defaults, role guards, API contracts and ML logic remain unchanged.

**Verification.** All 52 Vitest tests passed across 11 files, including the two local integration tests. TypeScript, ESLint, Prettier and the production build passed. The local automated Chrome harness checked all four images, panel proportions, content fit and page overflow at 320, 375, 768, 1024 and 1440px. Mouse hover, pinning, rapid switching, keyboard focus, Escape, touch emulation, reduced motion and the sign-in link passed. The rebuilt frontend is running on port 5173. All four photos returned HTTP 200. PostgreSQL and Redis passed the proxied health check.

**Files.** Under `frontend/`, added `src/components/landing/ExpandingEngineAccordion.tsx`, `src/components/landing/engine.css`, `src/app/navigation/engineLink.ts`, `public/images/engine-{scout,intel,audit,plan}.jpg` and `tests/unit/Engines.test.tsx`. Updated `src/modules/Landing.tsx`, `src/modules/authentication/Account.tsx`, `src/modules/operations/Command.tsx`, `package.json` and `package-lock.json`. Local browser checks and screenshots are in `.cache/ui-check/`.

**Known limitations and next task.** No blocking issues observed. Touch tests used emulation. Check native touch behavior on physical Safari and Android devices before public release.

## Neo-Brutalist frontend · 27 December 2026

**Completed.** Rebuilt the eleven landing sections, including the sticky navigation, three-line headline, angled tape, role links, original module illustrations, FAQ and launch section. The creator portrait is now in the team section. Screens 02–25 share the new controls, typography, role navigation, source labels, sharp borders, flat semantic colors and hard shadows. Updated the trend forecast, graph, Trust Passport, journey map, budget slider, Sankey and approval dialog.

**Architecture.** Local Fontsource packages serve Space Grotesk, Space Mono and Inter. Tailwind and the shared styles define the palette and geometry. Existing native controls and React components share styles. Motion respects reduced-motion preferences. The esbuild install permission is pinned to the reviewed 0.27.7 release. API contracts, role permissions, ML logic, money formatting and data sources are unchanged. The homepage feature label describes availability of features and does not measure service health. Role statements describe workflows and do not quote customers.

**Verification.** All 48 frontend tests passed across 10 files with both integration tests enabled. The original 44 tests remain in place. TypeScript, ESLint, Prettier and the Vite production build passed without warnings. The isolated Chrome walkthrough exercised all 25 screens at 375, 768 and 1440 pixels, plus registration, creator monitoring and counterfactual views. It found no page-level horizontal overflow, raw enum strings, failed HTTP responses, browser warnings or errors in the checked flows. The test exercised graph expansion, agent tabs, ₹10,00,000 to ₹6,00,000 recalculation, comparison, approval before activation, delivery, reporting and simulation. The style audit found no gradients, blurred shadows or generic rounded utility classes. Only avatars and circular illustrations retain a radius.

**Local run.** The rebuilt [frontend](http://127.0.0.1:5173/) is running. PostgreSQL and Redis passed the proxied health check. From the repository root use `docker compose up -d --build` to restart the stack. To repeat frontend checks in PowerShell, enter `frontend`, run `npm ci`, set `$env:RUN_INTEGRATION="1"` and run `npm run test`, `npx tsc --noEmit`, `npm run lint`, `npm run format:check` and `npm run build`. The local browser harness is `.cache/ui-check/jury.py`. The [updated offline walkthrough](.cache/jury/Neo-Walkthrough.html) contains 11 verified screenshots from isolated test accounts. The earlier walkthrough remains available.

**Known limitations and next task.** No blocking frontend bugs were observed. The supplied Space Grotesk family tops out at weight 700. Heavy headings use that face with a fine matching stroke. Wide data tables and diagrams retain internal scrolling on narrow screens. Browser checks used Chrome and isolated fixtures. Physical-device and cross-browser checks, official benchmark validation and live provider verification remain separate follow-up work.

### Changed files

Paths below are relative to `frontend/` unless noted.

| Area | Files |
| --- | --- |
| Dependencies, tokens, branding | `package.json`, `package-lock.json`, `tailwind.config.js`, `public/mark.svg`, `src/main.tsx` |
| Shared controls and shell | `src/components/ui/index.tsx`, `src/components/ui/Primitives.tsx`, `src/components/ui/Platforms.tsx`, `src/layouts/Workspace.tsx` |
| Public surfaces | `src/modules/Landing.tsx`, `src/modules/LandingArt.tsx`, `src/StatusPage.tsx`, `src/TrustPassport.tsx` |
| Intelligence and creators | `src/modules/trend-explorer/Explorer.tsx`, `src/modules/knowledge-graph/Graph.tsx`, `src/modules/advertisement-intelligence/Ads.tsx`, `src/modules/creator-network/Profile.tsx`, `src/modules/creator-network/Shared.tsx` |
| Campaigns | `src/modules/campaigns/Allocation.tsx`, `Planner.tsx`, `Report.tsx`, `Shared.tsx`, `Studio.tsx` in the same directory |
| Operations | `src/modules/operations/Settings.tsx`, `src/modules/operations/Shared.tsx` |
| Styles in `src/styles/` | `index.css`, `foundation.css`, `institutional.css`, `workspace.css`, `campaigns.css`, `creators.css`, `intelligence.css`, `operations.css`, `trustgate.css` |
| Tests and documentation | `tests/unit/Neo.test.tsx`, repository-root `PROJECT_STATUS.md` and local `.cache/jury/Neo-Walkthrough.html` |

## Local startup check

Started the five core Compose services and opened the homepage on port 5173.
The proxied health check passed for PostgreSQL and Redis. No startup issues
remain. Architecture and pending integration work are unchanged.

## Landing page revision · 27 December 2026

- Replaced the public rate table, post controls and follower tiers with the existing
  creator portrait image. The campaign planner and its pricing rules are unchanged.
- Updated the landing-page regression test, jury click path and first walkthrough capture.
- All 44 frontend tests, TypeScript, ESLint, Prettier and production build passed.
  Chrome verified the local homepage at 375, 768, 955 and 1440 pixels, including
  image loading, the Explore Platform link and horizontal layout.
- No new dependencies, known blockers or pending work for this revision.
  The next project task remains validation of official data and live integrations.

## Final jury review · 27 December 2026 local run

**Local rehearsal passed.** See the [final jury report and five-minute script](docs/FINAL_JURY_AUDIT.md)
and the [offline screen walkthrough](.cache/jury/Walkthrough.html). The walkthrough
is a local artifact with 11 verified captures. It uses isolated test accounts.

- All 136 Python tests and 44 frontend tests passed with zero skips. The
  Gaming Headset flow covered TrustGate, both budgets, rejection of the
  injected Creator D spike, human approval, separate review and disclosure,
  tracking, ripple provenance, attribution, regret and counterfactual analysis.
- TypeScript, production build, ESLint, Prettier and both Ruff checks passed.
  Chrome checked all 25 screens at 1440, 768 and 375 pixels. The final sweep
  found no failed responses, console warnings, page errors or document overflow.
- Sign-in now covers all demo agent APIs and the provider inventory. Official
  data remains admin-only. Trend snapshots validate the last eight weeks,
  forecast intervals and growth. The UI uses shared rupee, date and status
  formatting. Campaign pricing remains in the planner.
- Two isolated Demo Seed runs produced identical reports. ARIMA precision
  was 0.640 against 0.040 and 0.1646, with wins on five metrics at all
  five dates. Final interval coverage was 75.78% and 77.57%. Auditor F1
  and ROC-AUC were 0.9479 and 0.9808 against 0.6966 and 0.6535. All 20
  planner budgets satisfied every hard constraint.
- Compose was rebuilt and health checked. The five core services remain up.
  PostgreSQL uses 15432. The optional Neo4j service was tested and stopped.
- Open diagnostics include 69.13% mid-tier history-only final coverage,
  85.80% nano-tier tuning coverage, spike recall below the baseline and
  69.32% mean relative tuning regret. No final-test retuning was performed.
  Next, validate fresh data, the official CSV and live provider, merchant
  and campaign publisher integrations before any production launch.

## Prompt tracker

All 17 prompts have supplied scopes. All 25 screens are implemented.
The [demo runbook](docs/DEMO_RUNBOOK.md) covers setup and a six-minute
walkthrough. The measurements below apply to the local synthetic rehearsal.

| Prompt | Scope | Status |
| --- | --- | --- |
| 00 | Repository and infrastructure bootstrap | Complete |
| 01 | Core database schema, security and four-role RBAC | Complete |
| 02 | Benchmark ingestion, temporal splits and demo isolation | Complete |
| 03 | Agent 1, Trend Scout | Complete on DEMO_SEED |
| 04 | Agent 2, Influencer Intel | Complete on DEMO_SEED |
| 05 | Agent 3, Campaign Auditor | Complete on DEMO_SEED |
| 06 | Spending Planner, integer optimization and approval | Complete on DEMO_SEED |
| 07 | Marketing graph, intelligence cycle, public ads and ripples | Implemented and tested locally, live inputs pending |
| 08 | TrustGate, Product Trust Passport, Creator Truth Reviews and agency workflows | Implemented and tested locally |
| 09 | Social Connect OAuth, Creator Data Passport and consent | Implemented locally, live provider validation pending |
| 10 | Campaign execution, attribution, counterfactuals and five analytics modules | Implemented and tested locally, live inputs pending |
| 11 | Frontend foundation, Screens 01–05 and role-adaptive shell | Implemented and tested locally, live Google validation pending |
| 12 | Intelligence Center, Trend Explorer, Ad Intelligence and Marketing Knowledge Graph | Implemented and tested locally, live data validation pending |
| 13 | Creator network, Screens 10–14 | Implemented and tested locally. Live OAuth and forecast verification pending |
| 14 | Product TrustGate, Screens 15–18 | Implemented and tested locally |
| 15 | Campaign Studio, Spending Planner, Monitoring and Attribution, Screens 19–22 | Implemented and tested locally, live inputs pending |
| 16 | AI Command Center, Admin Operations, Settings and competition audit | Implemented and tested locally. Official CSV and live integrations pending |

## Completed in Prompt 00

- Added async FastAPI and SQLAlchemy, a Pydantic health response, Alembic
  configuration, and parallel PostgreSQL and Redis probes.
- Added an importable `ml_engine` package for Trend Scout, Influencer Intel,
  Campaign Auditor, Spending Planner, Counterfactual Engine and benchmarks.
  No models, predictions, seed data or business logic were added.
- Added an ARQ worker with a read-only Redis Streams diagnostic.
- Built the React 18 and TypeScript status page with Vite, Tailwind, React
  Router and TanStack Query. It shows manual and automatic checks.
- Added the six-service Compose configuration, local credential generation,
  ignore rules, dependency pins, npm lockfile, linting, tests and CI workflow.
- Preserved the original scaffolding, including the separate `ml/` tree.

## Completed in Prompt 01

- Applied [001_core_schema](backend/migrations/versions/001_core_schema.py)
  to local PostgreSQL 16. It creates the ten requested tables and
  `password_reset_tokens`. Prompt 02 adds the next revision.
- Added registration, login, rotating refresh, logout, session listing and
  revocation, forgot-password stub, TOTP setup and verification, account
  settings, role-specific profiles and security audit events.
- Added role and consent guards, admin-only user count, brand-only profile
  lookup, and interactive admin provisioning. No admin was provisioned in
  development. Screen 01 replaced the status landing page in Prompt 11.
- Added strict request validation, Redis throttling, source-scoped ORM post
  access, security tests and CI migration checks. See the
  [endpoint guide](backend/README.md) and [security notes](docs/SECURITY.md).

## Completed in Prompt 02

- Added the [validator and CLI](ml_engine/data/ingest.py) and the ADMIN-only
  `POST /api/v1/admin/benchmarks/ingest` endpoint with a dry run option.
  Both return structured quality reports. Invalid inputs produce no writes.
- Applied [002_benchmark_snapshots](backend/migrations/versions/002_benchmark_snapshots.py).
  The two isolated tables preserve external creator IDs without creating user
  accounts, assuming a platform or writing to production posts.
- Added [UTC partitioning and SplitGuard](ml_engine/data/splits.py). The
  final 56 days include the dataset end. The preceding 56 days are reserved
  for tuning. Only strictly earlier observations may reach fitting.
- Added a [fixed-seed generator](ml_engine/data/synthetic_benchmark.py).
  Its offline CSV and JSON report are ignored by Git. No official CSV has
  been supplied, imported or evaluated.

## Completed in Prompt 03

- Built [Trend Scout](ml_engine/agents/trend_scout) with pinned MiniLM,
  optional TF-IDF and SVD, 60 fixed topics, c-TF-IDF labels and a frozen
  joblib artifact. SplitGuard checks both fitting paths.
- Added UTC weekly aggregation, the eight-week eligibility check, four-week
  forecasts with 80% intervals, growth ranking and five-date evaluation
  for damped Holt, ARIMA, MA8, optional Prophet and both required baselines.
- Published the local MiniLM demo snapshot. Added validated
  [top topics](http://127.0.0.1:8000/api/v1/agents/trend-scout/trends/top),
  topic detail and [evaluation](http://127.0.0.1:8000/api/v1/agents/trend-scout/trends/evaluation)
  APIs. No production records, official benchmark rows or brand links were added.

## Completed in Prompt 04

- Built [Influencer Intel](ml_engine/agents/influencer_intel) with strictly
  earlier creator histories, simultaneous-post isolation, expanding TRAIN
  tier medians, frozen Trend Scout topics and TRAIN-only caption SVD.
- Fitted three CatBoost quantiles per prediction context. Calibrated on
  TUNING with finite-sample CQR. Added per-tier and overall coverage, MAE,
  RMSE, pinball losses and mean interval widths for both holdouts.
- Reloaded the saved models before preparing 320 demo creator forecasts,
  consistency labels and signed local SHAP drivers. Added the
  [creator forecast](http://127.0.0.1:8000/api/v1/creators/DEMO_SEED:0001/forecast)
  and [evaluation report](http://127.0.0.1:8000/api/v1/agents/influencer-intel/evaluation).

## Completed in Prompt 05

- Built [Campaign Auditor](ml_engine/agents/campaign_auditor) with rolling
  median and MAD, Isolation Forest, Local Outlier Factor, continuity gaps,
  frozen caption and topic drift, calibrated Trust Risk and evidence flags.
- Added a deterministic paired benchmark for all three alterations, the
  largest-jump baseline and the
  [comparison API](http://127.0.0.1:8000/api/v1/agents/campaign-auditor/evaluation).
- Added `POST /api/v1/agents/campaign-auditor/audit/creators` and its
  shorter `/api/v1/audit/creators` route for brief fit and avoid-list checks.
  Published original demo profiles for all 320 creators. Altered histories
  stay in memory and are never served as creator data.

## Completed in Prompt 06

- Added [competition and custom pricing](ml_engine/planner/pricing.py),
  [OR-Tools CP-SAT allocation](ml_engine/planner/optimizer.py) and an
  exact minimum-budget check after hard exclusions. Ordered post slots
  and funded creator counts enforce the competition limits.
- Added the [TUNING replay](ml_engine/planner/tune_weights.py) and
  [decision package](ml_engine/planner/explainer.py) with evidence from
  three agents, post counts, costs, performance scenarios, reserves,
  rejected alternatives, uncertainties and ±20% sensitivity.
- Added [planner endpoints](backend/app/api/v1/planner.py) for proposals,
  budget comparisons, review and human approval. Applied
  [003_planner_approvals](backend/migrations/versions/003_planner_approvals.py)
  to development PostgreSQL. No spending or payment operation was added.

## Completed in Prompt 07

- Added [migration 004](backend/migrations/versions/004_intelligence.py)
  for graph nodes and edges, public ads, campaign tracking events,
  prediction deltas and intelligence runs. Both repositories support
  idempotent writes and bounded, bidirectional graph exploration.
- Scheduled observe, understand, remember, compare, learn and recommend
  through ARQ. Recorded run health, per-stage counts, restricted and
  failed sources, anomalies, recalibration alerts and opportunities.
- Added the public snapshot importer, optional Meta connector and
  trusted campaign observation importer. Exposed the two public ad
  routes and three administrator routes for status, feed and graph.
- Linked responses to campaign content with a 14-day root window,
  confidence, source event and evidence type. Similarity-only matches
  are review items. No private ad metrics or offline fixtures were
  loaded into the development database.

## Completed in Prompt 08

- Added [TrustGate and agency storage](backend/migrations/versions/003_trustgate_agency.py)
  for products, encrypted evidence, seven checks, sample shipments, unpaid
  reviews and engagements, plus applications and issue reports.
- Added [assisted screening and human review](backend/app/services/trustgate.py).
  The API computes evidence hashes and restricts downloads to admins.
  Only admin reviewers can verify checks or approve and reject products.
  The public passport lists check results, supported and unsupported claims,
  references, limitations and dates without a composite trust score.
- Added creator discovery, applications, samples, receipt confirmation,
  issues and separate unpaid reviews. Added a [public passport page](frontend/src/TrustPassport.tsx)
  with a distinct unpaid review section. System status is now at `/status`.
- Added campaign-specific, brand-authorized agency engagements, applicant
  shortlisting, shipment coordination, commission records and dispute logs.

## Completed in Prompt 09

- Added [provider connectors](backend/app/connectors) for professional
  Instagram, read-only YouTube, and flag-controlled TikTok, Facebook and
  LinkedIn. Added browser-bound, single-use authorization state, encrypted
  credential rotation, disconnect and safe provider capability reporting.
- Applied [005_social_connect](backend/migrations/versions/005_social_connect.py)
  after TrustGate. Posts can now identify the exact connected account.
  Added [scheduled ARQ sync](workers/tasks/social_sync.py), restricted
  connector status, retry scheduling and creator/admin sync logs.
- Added [Creator Data Passport](backend/app/services/creator_passport.py)
  with connected profiles, public aggregates, performance consistency,
  assigned topic and collaboration counts, freshness and a source-checked
  reader for live Agent 2 intervals. Private analytics and audience grants
  are independently revocable per brand or agency.

## Completed in Prompt 10

- Applied [004_campaigns_attribution](backend/migrations/versions/004_campaigns_attribution.py)
  after `005_social_connect`. Added five campaign tables, immutable allocations,
  plan matching and activation checks. Existing revision names remain unchanged.
- Added [campaign routes](backend/app/api/v1/campaigns) for drafts, live OR-Tools
  plans, explicit brand approval, activation, deliverables, disclosure review,
  verification, completion and cancellation. Verification records forecast
  errors for the intelligence worker.
- Added unique links and promo codes, signed idempotent [conversion ingestion](backend/app/api/v1/tracking.py),
  direct and modeled attribution, creator and platform reporting, performance
  comparisons and copilot alerts. The frontend proxies short links.
- Added the [counterfactual engine](ml_engine/counterfactual/engine.py) and
  [reporting service](backend/app/services/campaign_analytics.py) for Creator
  Time Machine, Campaign Autopsy, Audience Fatigue Detector, Collaboration Finder,
  Budget Regret Score and creator-exclusion simulations.

## Completed in Prompt 11

- Added a responsive [landing page](frontend/src/modules/Landing.tsx), shared
  components and desktop and mobile navigation. Preserved the public Trust
  Passport and moved the service status page to `/status`.
- Built sign-in, registration, recovery requests, three public account
  choices, role-specific profile editing, creator connection handoff,
  authenticated session restoration and logout. Optional Google sign-in
  uses explicit linking, signed identity checks, a one-use challenge and
  existing two-factor checks. Applied `006_google_signin`.
- Saved all 25 screens in [the supplied matrix](docs/RBAC_MATRIX.md).
  Added [RoleGuard](frontend/src/app/navigation/RoleGuard.tsx), direct
  navigation denial, a 403 screen, server-side role checks and object
  checks for creator consent, campaign participants and active client
  agreements. Ad routes now require an authorized account.
- Added the [overview endpoint](backend/app/api/v1/overview.py) and
  [dashboard](frontend/src/modules/dashboard/Dashboard.tsx). Business users
  see six indicators, direct purchase trends, intelligence signals, recent
  campaigns and pending approvals. Creators see their own post performance,
  connection health, deliverables and current verified opportunities.

## Completed in Prompt 12

- Added Screens 06–09 to the existing shell. The [Intelligence Center](frontend/src/modules/intelligence-center/Center.tsx)
  shows cycle stages, source and account health, synchronization times,
  collected posts, eligible public ad activity and topic warnings.
- Added the [Trend Explorer](frontend/src/modules/trend-explorer/Explorer.tsx)
  with search, category filters, weekly observations, four-week forecasts,
  shaded 80% intervals, historical comparison and source-specific links.
- Added [Ad Intelligence](frontend/src/modules/advertisement-intelligence/Ads.tsx)
  with searchable public creatives, a persistent transparency notice and
  a comparison of first observations across two seven-day periods.
- Added the [Knowledge Graph](frontend/src/modules/knowledge-graph/Graph.tsx)
  with typed filters, ripple provenance, a relationship inspector, neighbor
  expansion, keyboard navigation, pan, zoom, reset and a mobile directory.
  Both ad and graph access exclude Influencers in the UI and API.
- Rebuilt the local stack. Use [the frontend guide](docs/FRONTEND.md)
  for routes and controls. The existing Docker setup installs the pinned
  dependencies. For host development, run `npm ci` inside `frontend`.

## Completed in Prompt 13

- Added [Creator Discovery and Profiles](frontend/src/modules/creator-network)
  with search, ten filters, sorting, comparison of two or three creators,
  optional public pricing and an interactive monthly Creator Time Machine.
- Extended Connect Social Accounts with five provider cards, permissions,
  sync status, manual sync, reconnect and confirmed disconnect. Applied
  [007_creator_network](backend/migrations/versions/007_creator_network.py)
  for organization account ownership, consent requests and marketplace declines.
- Added Creator Data Passports with source freshness, a conditional 80%
  forecast interval and separate controls for analytics and audience access.
  Creators manage requests and grants in their own passport.
- Added the verified marketplace with a Product Trust Passport drawer and
  offer details. Creators can apply, request samples and decline opportunities.
  Agencies and admins can inspect listings.

## Completed in Prompt 14

- Added the [Product TrustGate screens](frontend/src/modules/trustgate)
  for submission, review and testing. The four-step submission flow accepts
  structured specifications, claims, private photos, evidence and sample terms.
- Added the seven-check review center, manual evidence selection, requests
  for information, seller replies and an append-only decision timeline.
  Brand and agency review views are read-only and scoped to authorized products.
  The server limits check changes, requests and decisions to administrators.
- Extended the [public passport](frontend/src/TrustPassport.tsx) with
  clickable evidence references, itemized status badges and explicit
  physical safety limitations. Verified and unverified claims stay separate.
- Added shipment coordination, receipt confirmation, unpaid reviews with
  private evidence, issue reporting and a distinct tab for disclosed paid
  campaign posts. Creators see only their own paid posts.

## Completed in Prompt 15

- Screen 19 adds the campaign journey, verified product selection, brief,
  targeting, INR budget, pricing mode, schedule and minimum creator count.
  Both the form and the campaign API check product eligibility.
- Screen 20 recalculates through campaign-specific OR-Tools previews. The
  Sankey shows budget flows and reserve. Selection evidence, alternatives,
  risk notes, sensitivity and budget comparisons support the owner's review.
  Approval requires confirmation. Activation is a separate action.
- Screen 21 tracks assignments, disclosure, verified metrics, copilot alerts,
  UTM links, promo codes and campaign-scoped ripple evidence. Creators can
  submit their own posts and see only their own assignments and attribution.
- Screen 22 separates direct conversions from estimates, compares verified
  views with forecasts and exposes creator and platform breakdowns. Its
  analysis tab covers creator exclusion, autopsy, budget regret, fatigue and
  collaboration suggestions. Missing measurements remain unavailable.

## Completed in Prompt 16

- [AI Command Center](frontend/src/modules/operations/Command.tsx) displays
  six cards, the human approval rule, recorded activity, versions, input
  dates, alerts and three interactive benchmark comparisons. A 30-second
  refresh reads current reports. Offline evaluations, public observations
  and scoped workspace records keep their own provenance. Only admins may
  select the official benchmark source.
- [Admin Operations](frontend/src/modules/operations/Admin.tsx) adds account
  search, role changes for unused non-admin profiles, suspension and review,
  integration configuration, health checks, sync logs, failed-job retries,
  CSV validation and import, audit events, relative prediction error alerts
  and support and deletion queues. Protected actions require admin access.
- [Settings](frontend/src/modules/operations/Settings.tsx) has twelve
  sections for brands and agencies. Team & Access is hidden from creators
  and admins. Added preferences, identity changes, TOTP and session tools,
  consent management, in-app invitations, account exports, issue reporting,
  deactivation and confirmed deletion. Existing profile editing and Google
  linking remain available.
- Added a [Gaming Headset rehearsal](tests/backend/test_headset.py) and
  [offline benchmark checks](scripts/audit_demo.py). The rehearsal uses a
  temporary PostgreSQL database and test-only publisher files. No real
  identities, purchases, verification claims or spend were created.

## Decisions

- [ADR 019](docs/ARCHITECTURE_DECISIONS.md) and
  [migration 010](backend/migrations/versions/010_operations.py) separate
  account preferences, human identity review, team invitations and requests.
  The API receives configuration indicators for worker Meta credentials.
  Team assignments cannot grant platform roles or override campaign ownership.
  The last active admin and records with protected links cannot be deleted.
  No new runtime dependency was added.

- [ADR 018](docs/ARCHITECTURE_DECISIONS.md) binds the reviewed budget to
  current inputs and solver results. A stale preview requires another review.
  [009_campaign_target](backend/migrations/versions/009_campaign_target.py)
  treats the target as a minimum of 4–500 creators, defaulting to four.
  Only the owning brand can approve and activate. The per-post 80% intervals
  have no guaranteed joint coverage when summed.

- [ADR 017](docs/ARCHITECTURE_DECISIONS.md) stores immutable history and
  encrypted attachments through [008_trust_workspace](backend/migrations/versions/008_trust_workspace.py).
  Admin forms send the latest event ID to reject stale edits. Older entries
  preserve available audit facts. Public references expose cited document
  types and identifiers. A separate HTTPS image can be used for the marketplace.

- [ADR 016](docs/ARCHITECTURE_DECISIONS.md) separates public observations,
  analytics and audience grants. Public consistency uses observed YouTube
  views. Audience fit is creator-declared. Forecasts require an authorized,
  source-matched artifact. Organization sync never populates creator history.

- Load Recharts and Cytoscape.js on demand. Present one frozen catalog at
  a time, independent of the live intelligence feed. Check visibility and
  client relationships on graph reads and derive conversion nodes only
  from authorized direct purchases. See [ADR 015](docs/ARCHITECTURE_DECISIONS.md).

- Generate the frontend permission snapshot from the Markdown matrix and
  test parity. The API independently checks access to resources. Preserve
  the browser Host through Vite for same-origin authentication. Only a
  session-change marker is stored in local storage. Access tokens remain in
  memory. See [ADR 014](docs/ARCHITECTURE_DECISIONS.md).

- Live plans require consented applicants and account-specific OAuth evidence.
  Use one platform per creator per campaign. Preserve offline planner flows
  separately. Compare alternatives using the original budget, constraints
  and frozen candidate pool. Keep direct transactions separate from estimates.
  See [ADR 013](docs/ARCHITECTURE_DECISIONS.md).

- Recheck permissions on every passport read and connection identity
  before completing a background sync. Disconnect clears local tokens
  before provider revocation. User login signing secrets stay out of
  workers. Never use an offline snapshot for a live identity.
  See [ADR 012](docs/ARCHITECTURE_DECISIONS.md).

- The requested revision `003_trustgate_agency` follows `004_intelligence`.
  Both earlier migrations and their identifiers are preserved. Use full
  revision IDs. A product represents one opportunity in a brand campaign.
  Only currently approved products are discoverable. Approval requires
  verified identity and product documentation and a future review deadline.
  Expiry is evaluated at read time. Editing a check withdraws approval.
  See [ADR 011](docs/ARCHITECTURE_DECISIONS.md).

- Keep PostgreSQL as the local graph and select Neo4j explicitly in
  production. Rebuild the current projection from authorized records.
  Use a separate namespace for each deployment. Graph links retain
  direction during exploration. Only a creator submission, hashtag,
  mention or tracked link supports a ripple edge.
  See [ADR 010](docs/ARCHITECTURE_DECISIONS.md).

- Require one funded first post for every selected creator. Hard conflicts
  and critical trust blocks are excluded before solving. Return only
  proven optima. Use competition pricing by default, and configured,
  dataset-specific cards for custom pricing. No automatic rate fallback.
- Recompute historical agent signals before selecting weights. Keep
  validation outcomes strictly inside TUNING. Read current signals only
  after selection. ACTIVE requires an immutable approval matching the
  proposal and authenticated owner. See [ADR 009](docs/ARCHITECTURE_DECISIONS.md).

- Use separate reference, calibration and evaluation creators for history
  detection. Freeze both methods' thresholds before evaluation. Use the
  existing TRAIN-only topic mapper for drift and guarded TF-IDF caption
  vocabulary for live brief comparisons. Keep history risk independent of
  campaign preferences. See [ADR 008](docs/ARCHITECTURE_DECISIONS.md).

- A creator-only GET has no draft or scheduled timestamp. Use a separately
  calibrated history-only model for that route. Evaluate the known-draft
  model separately. Keep generic performance units unless the source
  confirms views or likes. Publish source-specific JSON and restrict
  BENCHMARK_CSV to ADMIN. No OAuth reads or production writes.

- Fit on TRAIN only. Replay prior observations with fixed parameters at
  each origin. ARIMA(1,0,0) supplies published forecasts independently of
  test results. Serve source-specific JSON through a read-only mount.
  BENCHMARK_CSV requires an active ADMIN. The signed-in default is DEMO_SEED.

- Use PostgreSQL 16 with pgvector available, Redis 7 and optional Neo4j 5.
  Windows uses ports 5432 and 5433, so the project uses 15432. Vite forwards
  relative API calls to FastAPI. ARQ runs diagnostics and the intelligence cycle.
- Keep DEMO_SEED offline, BENCHMARK_CSV in immutable snapshots and OAuth
  observations in source-scoped social posts. OAuth defaults to disabled and the
  pricing mode is reserved as `COMPETITION_RATE_CARD`.
- Deduplicate by creator ID, UTC timestamp and caption before applying
  minimums. Reject conflicting metrics. Reordered identical files reuse
  the same snapshot. Never recalculate splits per creator or training batch.
- Profile IDs share account UUIDs. Organization grants allow only the
  specific read scope, and only the creator may edit their private data.
- Use Argon2id, ten-minute access JWTs, 30-day sessions, HttpOnly refresh
  cookies, server-side HMAC digests and AES-256-GCM private fields.
  Reusing a rotated cookie invalidates that session. Access checks always
  use the active session and account in PostgreSQL.
- See [decision records](docs/ARCHITECTURE_DECISIONS.md) and
  [API conventions](docs/API_CONVENTIONS.md).

## Local setup

Use Docker Desktop with Linux containers and Python 3.11 or newer. Run
commands from the repository root. The setup script generates local secrets
once and preserves an existing `.env`. Do not commit this file.

```powershell
python scripts/setup/init_env.py
docker compose up --build -d --wait
docker compose exec backend alembic -c backend/alembic.ini upgrade head
docker compose ps
```

For an existing installation with PostgreSQL and Redis running, upgrade
the application and schema from the root. The frontend image installs
`d3-sankey` 0.12.3 and `@types/d3-sankey` 0.12.4. For a host checkout,
run `npm ci` inside `frontend` to install the updated lockfile.

```powershell
docker compose build backend workers frontend
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up -d --wait backend workers frontend
```

Open [Campaign Studio](http://127.0.0.1:5173/campaigns/new) with a brand,
agency or admin account. See [campaign setup](docs/CAMPAIGNS.md) for live
forecast inputs and merchant integration.
Use the same browser host for sign-in and the social return URL.
See [Social Connect](docs/SOCIAL_CONNECT.md) for provider configuration.
Open the [landing page](http://127.0.0.1:5173), [status page](http://127.0.0.1:5173/status),
[health check](http://127.0.0.1:8000/api/v1/health)
or [API reference](http://127.0.0.1:8000/docs). Rebuild after source changes.
PostgreSQL listens locally on 15432 and Redis on 6379. These development
services bind to loopback. For optional Neo4j, run
`docker compose --profile graph up -d neo4j` and open [Neo4j Browser](http://127.0.0.1:7474).
Use `docker compose --profile graph down` to stop all profiles without deleting volumes.
Keep the original database password while reusing a database volume.
Keep existing signing and encryption keys. For an initial administrator,
run `docker compose exec backend python -m backend.scripts.create_admin`
in an interactive terminal. Public registration cannot create admins.

### Host development and testing

Use Python 3.13 for parity with the containers and Node.js 24 for the frontend.
PowerShell commands below use `npm.cmd` to avoid script execution policy issues.
On macOS or Linux activate the virtual environment with `source .venv/bin/activate`
and use `npm`. For a full local installation, run the following once.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
npm.cmd ci --prefix frontend
```

To develop with hot reload, stop the Compose application services first so
that their ports are free. Start only the dependencies.

```powershell
docker compose stop frontend workers backend
docker compose up -d --wait postgres redis
alembic -c backend/alembic.ini upgrade head
```

Run each process in a separate terminal from the root, with the virtual
environment activated for Python commands.

```powershell
python -m uvicorn backend.app.main:app --reload
arq workers.main.WorkerSettings
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

### Automated checks

The default tests work without running services. To include all live checks,
start the stack and set `$env:RUN_INTEGRATION = "1"` in PowerShell or
`export RUN_INTEGRATION=1` in a POSIX shell before these commands.

```powershell
pytest
ruff check .
ruff format --check .
cd frontend
npm.cmd run build
npm.cmd run test
npm.cmd run lint
npm.cmd run format:check
cd ..
```

With the database running, inspect migration state using
`alembic -c backend/alembic.ini current`. Expect `010_operations (head)`.
Run `alembic -c backend/alembic.ini check` to detect model drift. Live auth
tests create and remove a unique scratch database and require CREATEDB on
the local test server. Never downgrade a database containing valued data.
The [CI workflow](.github/workflows/bootstrap.yml) uses the two core dependencies only.

### Benchmark setup

With the project environment activated, run the following from the root.

```powershell
python -m ml_engine.data.synthetic_benchmark
python -m ml_engine.data.ingest validate --demo data/synthetic/demo_seed.csv
```

The local report is at `data/validation/demo_seed.report.json`. See the
[benchmark guide](docs/BENCHMARKS.md) for the separate official import path,
file limits and guarded fitting example.

### Trend Scout setup

After the benchmark setup, run these commands from the activated environment.

```powershell
python -m pip install -r ml_engine/requirements-transformers.txt
python -m ml_engine.agents.trend_scout data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

For CPU-only CI, development requirements already include the lightweight
path. Skip the transformer install and add `--tfidf`. See the
[Trend Scout guide](docs/TREND_SCOUT.md) for custom dates and sources.

### Influencer Intel setup

After running Trend Scout for the same CSV, install the updated dependencies
and build the offline forecast snapshot. The default uses generic performance
units. See the [run guide](docs/INFLUENCER_INTEL.md) for other inputs.

```powershell
python -m pip install -r backend/requirements-dev.txt
python -m ml_engine.agents.influencer_intel data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

### Campaign Auditor setup

After creating the matching Trend Scout snapshot, run the following in
the activated project environment. See the [audit guide](docs/CAMPAIGN_AUDITOR.md)
for a sample brief and the full benchmark protocol.

```powershell
python -m ml_engine.agents.campaign_auditor data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
```

### Spending Planner setup

After generating all three matching agent snapshots, run the following
from the activated environment. The [planner guide](docs/SPENDING_PLANNER.md)
includes sample requests, authentication, pricing and approval instructions.

```powershell
python -m pip install -r backend/requirements-dev.txt
python -m ml_engine.planner.tune_weights data/synthetic/demo_seed.csv --demo
docker compose up -d --build --wait backend
docker compose exec backend alembic -c backend/alembic.ini upgrade head
```

### Marketing intelligence setup

After upgrading to head, run
`docker compose exec workers python -m workers.tasks.intelligence_cycle`
for an immediate refresh. ARQ schedules subsequent runs every 15 minutes.
Use the [intelligence guide](docs/INTELLIGENCE.md) for public snapshot and
campaign event imports, Meta settings and the optional Neo4j profile.
Set `RUN_NEO4J=1` along with `RUN_INTEGRATION=1` when testing both graph
implementations with Neo4j running. The normal suite uses PostgreSQL alone
for graph integration tests.

### TrustGate setup

Rebuild the backend and frontend, then apply Alembic head using the
[TrustGate guide](docs/TRUSTGATE.md). Use the existing authentication
and encryption configuration. No extra dependency or provider credential
is needed. Start with [submission](http://127.0.0.1:5173/products/submit),
then open the [review center](http://127.0.0.1:5173/trustgate/review).
Use its public passport link. After a creator requests a marketplace
sample, open [product testing](http://127.0.0.1:5173/product-testing).

### Social Connect setup

Upgrade to head, rebuild the backend and workers and inspect
[provider readiness](http://127.0.0.1:8000/api/v1/social/providers).
See [Social Connect](docs/SOCIAL_CONNECT.md) for callback registration,
optional credentials, read-only permissions, sync and grant management.
No new packages are required.

### Campaign execution setup

Upgrade to head and rebuild the services. See the [campaign guide](docs/CAMPAIGNS.md)
for the server-side live signal and forecast contracts, consent, tracking URLs,
webhook authentication and reporting definitions. Set a dedicated
`CONVERSION_WEBHOOK_SECRET` in the backend and checkout sender before accepting
events. No new packages are required. Run the isolated campaign tests with
`RUN_INTEGRATION=1` and `pytest tests/backend/test_campaigns.py`.

### Frontend and identity setup

Rebuild the local services and upgrade to head. See [frontend setup](docs/FRONTEND.md)
for onboarding, Google client configuration, data definitions and testing.
No additional runtime package is required. After editing the permissions
table, run `python -m backend.app.core.screens` and format the generated JSON
with Prettier. Rebuild the backend and frontend together.

## Prompt 16 verification

**Local demo and review checks passed. Official competition scores and
live commercial operation remain unverified.**

| Check | Observed result |
| --- | --- |
| Full pytest with PostgreSQL, Redis and Neo4j | 132 passed, 0 failed, 0 errors, 0 skipped. 77 backend and 55 ML tests |
| Vitest with the live API proxy | 41 passed across 8 files |
| Build and static checks | TypeScript, Vite, ESLint, Prettier, Ruff lint and formatting passed |
| Local Python dependencies | `python -m pip --python .venv check` found no broken requirements |
| Database | Upgrade, downgrade and re-upgrade in scratch databases. Local head 010, no drift |
| Browser | Chrome at 375, 820 and 1440 px. Three new pages, benchmark tabs, settings for all roles, a saved name after reload and direct URL denials |
| Operations | Compose validated. Five core services running. Direct and proxied health and ARQ checks passed. New endpoints returned 401 anonymously |
| Cleanup | Temporary databases removed. Optional Neo4j stopped after testing |

The first full suite was interrupted when the local services stopped.
Two syntax mistakes in the temporary Chrome harness were repaired before
the final walkthrough passed. No application tests were disabled.
The recorded totals come from a complete rerun, with local JUnit output in
`.cache/audit16/pytest.xml`. The virtual environment is managed by uv and
has no standalone pip module. The host pip checked that environment directly.
Joblib reported missing Windows `wmic` during MiniLM evaluation and used
logical CPU counts. No warning filters were added.

### Fresh MiniLM and OR-Tools audit

The isolated `.cache/audit16` run used 16,800 DEMO_SEED posts from 320
creators, dataset prefix `6d607724fdcb`. All four pipeline commands and
`python -m scripts.audit_demo .cache/audit16` passed. The pytest ML
fixtures also exercised the CPU embedding fallback.

| Agent | Measured result | Interpretation |
| --- | --- | --- |
| Trend Scout | Five-date ARIMA Precision@10 and Recall@10 0.640, NDCG@10 0.706, MAE 2.632, MAPE 16.75% | Precision beat previous-month 0.040 and 100-seed random 0.1646. ETS precision was 0.520 |
| Influencer Intel, history | TUNING 80.06%, FINAL_TEST 75.78%. Held-out pinball q10/q50/q90 649.29 / 2107.07 / 2047.97 | Overall within the strict 75–85% band |
| Influencer Intel, with draft | TUNING 80.06%, FINAL_TEST 77.57%. Held-out pinball 677.32 / 2077.24 / 1943.78 | Overall within the strict band |
| Campaign Auditor | Mixed F1 0.9479 vs 0.6966, ROC-AUC 0.9808 vs 0.6535 | Higher overall than Largest Jump. F1 on spike, deletion and topic swap was 0.8901, 0.9746 and 0.9746 respectively |
| Spending Planner | 27 triples, 1,681 TUNING outcomes, mean 0.7642 observed performance units per INR, 69.32% mean relative regret | All allocation constraints passed. Substantial hindsight gap remains |

The standalone offline Gaming Headset brief selected 20, 15 and 5 creators
at ₹10,00,000, ₹6,00,000 and ₹2,00,000 respectively. Each used the available
budget in that replay. The separate integration test used eight temporary
applicants with one known topic, fitted ARIMA, CatBoost quantiles with CQR,
integrity detectors, a brief scorer, a small pre-campaign risk grid and real
CP-SAT solves. It excluded Creator D after an injected fivefold jump at
both requested budgets. It checked approval, separate activation, unpaid
review, ad disclosure, UTM redirect, signed test purchase, two connected
replies with provenance, direct attribution, regret, autopsy and creator
exclusion. The live API requires application and consent before matching.

### Step-by-step demo

1. Start Docker and follow [local setup](#local-setup). Verify the status
   page and use the CLI if an administrator has not been provisioned.
2. Open [AI Command Center](http://127.0.0.1:5173/ai-command-center)
   as a brand, agency or admin. Show Demo Seed, the governance banner,
   five forecast origins, coverage warnings and alteration comparisons.
3. From the root set `$env:RUN_INTEGRATION="1"` and run
   `.venv\Scripts\python.exe -m pytest -v tests/backend/test_headset.py`.
   Explain the two budgets, approval and separation of paid and unpaid work.
4. Open [Admin Operations](http://127.0.0.1:5173/admin/operations) as an
   admin. Show integration status, verification, CSV validation and audit
   records. Use the official CSV only when available.
5. Compare [Settings](http://127.0.0.1:5173/settings) across roles. Show
   consent controls for creators and team invitations for organizations.
   See the [full demo script and repeatable commands](docs/DEMO_RUNBOOK.md).

## Prompt 15 verification

- All 129 Python tests passed with PostgreSQL, Redis and optional Neo4j.
  Coverage includes revised budgets, stale approval inputs, permissions,
  per-post comparisons and a two-hop ripple chain excluding unrelated links.
  Ruff lint and formatting passed.
- All 35 Vitest tests passed with integration enabled. TypeScript, the Vite
  production build, ESLint and Prettier passed.
- Isolated Chrome checks at 375, 820 and 1440 px covered the campaign flow,
  including ₹10,00,000 to ₹6,00,000 recalculation, comparison, missing inputs,
  infeasibility, confirmation, activation, creator monitoring and reports.
  These checks used temporary accounts and test forecasts. No money moved.
- Rebuilt backend, workers and frontend. Applied migration 009 and checked
  for schema drift. API, PostgreSQL, Redis and ARQ health checks passed.
  Stopped optional Neo4j and reran all 35 frontend tests on the core stack.

## Prompt 14 verification

- All 128 Python tests passed with PostgreSQL, Redis and optional Neo4j.
  Integration tests covered migration round trips, admin-only actions,
  stale requests, history protection, private attachments, scoped paid posts
  and the shipment lifecycle. Ruff checks and formatting passed.
- All 30 Vitest tests passed with integration enabled, including the
  [TrustGate tests](frontend/tests/unit/TrustWorkspace.test.tsx).
  TypeScript and Vite production build, ESLint and Prettier passed.
- Chrome exercised all four screens at 375, 820 and 1440 pixels without
  horizontal overflow. Temporary accounts in a disposable database tested
  submission, requests and replies, human review, anonymous passport access,
  sample dispatch, receipt, review attachment upload and issue reporting.
- Rebuilt the app containers and applied Alembic head locally with no
  schema drift. API proxy and ARQ health checks passed. Restored the
  default five services after testing the optional graph profile.

## Prompt 13 verification

- All 127 Python tests passed with PostgreSQL, Redis and optional Neo4j.
  Ruff checks and formatting passed. Alembic reached `007_creator_network`
  with no model drift. The API proxy and ARQ worker passed health checks.
- All 24 Vitest tests passed with integration enabled, including the
  [creator network tests](frontend/tests/unit/CreatorNetwork.test.tsx).
  TypeScript, Vite production build, ESLint and Prettier passed.
- Chrome checks at 375, 820 and 1440 pixels found no horizontal overflow.
  A disposable database and mocked YouTube transport exercised comparison,
  the timeline, connection cards, consent requests, analytics-only access,
  denial after revocation, the trust drawer, applications and sample requests.

## Prompt 12 verification

- All 124 Python tests passed with PostgreSQL, Redis and Neo4j. All 18
  Vitest tests passed with integration enabled. Production build, ESLint,
  Prettier, Ruff and Compose validation passed. Alembic reported no drift
  at `006_google_signin`. The API proxy and ARQ health checks passed.
- Chrome exercised the four routes at 375, 820 and 1440 pixels against
  a disposable database. Checks covered forecast bands and comparison,
  a canvas node click, keyboard inspection, ripple filtering, neighbor
  expansion, zoom and reset. No horizontal page overflow was observed.
- The running service returned 60 DEMO_SEED topics. The default graph
  backend is PostgreSQL. Stopped the optional Neo4j test container.

## Prompt 11 verification

- 124 Python tests passed with PostgreSQL, Redis and Neo4j, including
  migration round trips, scoped dashboard totals, consent revocation,
  agency closure, creator-only attribution and identity linking. Google
  credential tests used temporary signing keys. Ruff checks passed.
- All 15 frontend tests passed with integration enabled. The TypeScript
  production build, ESLint, Prettier and Compose validation passed.
  Alembic reached `006_google_signin` with no model drift.
- Chrome checks covered 375, 820, 1024 and 1440 pixel widths. A disposable
  database and temporary accounts exercised three registration and
  onboarding flows, admin login, dashboard reloads, drawers, denied URLs
  and logout. A test-only Playwright helper was installed in the ignored
  workspace cache.

## Prompt 10 verification

- All 121 Python tests passed with PostgreSQL, Redis and optional Neo4j.
  The [campaign suite](tests/backend/test_campaigns.py) used an isolated
  PostgreSQL database and temporary model files. It covered offline source
  rejection, human approval, TrustGate rechecks, disclosure, redirect and
  webhook totals, duplicate delivery, revocation, the learning loop,
  schema validation for all five modules, counterfactuals, demographic
  overlap thresholds and increasing regret for worse plans.
- Migration upgrade, downgrade, re-upgrade and schema drift checks passed.
  Applied the new head to the local database. It contained zero campaigns.
  Ruff lint and format checks, all four frontend tests, production build,
  ESLint, Prettier and Compose validation passed.
- Started Docker Desktop and rebuilt the services. Direct and proxied health
  returned 200, anonymous campaign reads returned 401 and unknown codes
  returned 404. The unconfigured webhook returned 503. Worker health passed.
  Five core services remain running. The optional Neo4j test service was stopped.

## Prompt 09 verification

- 117 Python tests passed with PostgreSQL, Redis and optional Neo4j.
  Eight social tests used HTTPX mock transports and covered state tampering,
  wrong provider, replay, browser and session binding, account types,
  encryption, token rotation, repeated sync, rate limits, narrow optional
  provider capabilities, disconnect and per-organization revocation.
  Upgrade, downgrade and model drift checks passed.
- All four frontend tests, production build, ESLint, Prettier, Ruff lint,
  formatting and Compose validation passed. Local Alembic head is
  `005_social_connect`. The direct API and frontend proxy returned
  200 for health, 401 for protected routes and 400 for invalid callback state.
- All five providers reported NOT_CONFIGURED. The development database
  had zero social accounts. A real queued ARQ scheduler run selected zero
  accounts. Worker health passed. Five core services remain running and
  the optional Neo4j test container was stopped.

## Prompt 08 verification

- All 109 Python tests passed with live PostgreSQL, Redis and Neo4j enabled.
  Five TrustGate tests exercised strict inputs, unsupported claims, lab
  evidence, admin-only decisions, cross-product and cross-brand denial,
  approved-only discovery, expiry and reopening, shipment ownership,
  receipt, review separation, shortlisting, commissions and disputes.
  Direct database checks rejected a non-admin reviewer, a premature
  review and attempts to mark a review paid.
- Migration upgrade and downgrade passed in the disposable database.
  The local database reached `003_trustgate_agency` with no model drift.
  All four frontend tests, production build, ESLint, Prettier and both
  Ruff checks passed.
- FastAPI and the frontend proxy returned 200 for health, 401 for
  anonymous protected requests and 404 for an unknown product. The
  passport page route served the application. The local products table
  remained empty. The five core services are running, ARQ health passed
  and the temporary Neo4j service was stopped after regression testing.

## Prompt 07 verification

- All 104 Python tests passed with PostgreSQL, Redis and the optional
  Neo4j integration enabled. Ten intelligence tests covered deduplication,
  brand traversal, ripple evidence and timing, source isolation, revocation,
  alerts, private-field rejection and sanitized failure reporting.
  Migration upgrade, downgrade and drift checks passed in a disposable
  database. The local database is at `004_intelligence` with no drift.
- Ruff lint and formatting, Compose configuration, the frontend production
  build and all three frontend tests passed. The API and frontend proxy
  returned 200 for health and both ad routes, and 401 for anonymous
  graph and intelligence requests.
- A queued Docker ARQ job finished all six stages with PARTIAL status.
  Posts, analytics and Meta were restricted. Public snapshots and tracking
  events were empty. Worker health passed. Stopped the optional Neo4j
  container after testing and left all five core services running.

## Prompt 06 verification

- Demo replay used November 23, 2024 at 12:00 UTC as the origin and
  1,681 TUNING observations before January 4, 2025 at 12:00 UTC. Tested
  27 weight triples at three budgets. Saved lambda 0.5, mu 4445.4616 and
  gamma 2222.7308 at full precision in ignored `models/planner_weights.json`.
  Mean observed performance per INR was 0.764. Mean relative regret
  against the feasible hindsight optimum was 69.32%.
- Offline pytest passed 68 tests and skipped 26 live tests. The full
  suite passed 94, including 20 budgets, brute-force optimality, tier
  boundaries, extreme mega predictions, trust and avoid exclusions,
  custom cards, TUNING isolation, migration round trips and approval guards.
- All three frontend tests, Compose validation, Ruff lint and formatting
  passed. The database is at head with no schema drift. FastAPI and the
  Vite proxy returned healthy status and rejected anonymous optimization.

| Budget | Authenticated API test | Docker solver and explanation | Demo creators selected |
| --- | ---: | ---: | ---: |
| ₹10,00,000 | 0.458 s | 0.367 s | 20 |
| ₹6,00,000 | 0.295 s | 0.187 s | 15 |
| ₹2,00,000 | 0.157 s | 0.099 s | 5 |

The API test used FastAPI TestClient with a temporary PostgreSQL database
and the CPU fallback. The separate Docker timings and creator counts
used the saved MiniLM demo reports. Both included sensitivity calculations.

## Prompt 05 verification

MiniLM demo run with seed 42. The 128 reference creators and 96 calibration
creators used TRAIN observations only. The 96 evaluation creators had
FINAL_TEST activity. Each complete original history was paired with each
alteration, yielding 288 pairs. The same controls were reused across types.

| Challenge | Auditor F1 | Baseline F1 | Auditor ROC-AUC | Baseline ROC-AUC |
| --- | ---: | ---: | ---: | ---: |
| Overall | 0.948 | 0.697 | 0.981 | 0.653 |
| Fivefold spike over 14 days | 0.890 | 0.860 | 0.942 | 0.780 |
| Delete one third of elapsed time | 0.975 | 0.331 | 1.000 | 0.451 |
| Swap the last five posts | 0.975 | 0.788 | 1.000 | 0.730 |

- Overall precision and recall were both 94.79%. The baseline reached
  69.18% precision and 70.14% recall. Five original creators triggered
  false alarms. Spike recall was 84.38% versus 98.96% for the baseline.
- Offline pytest passed 57 tests with 24 live checks skipped. Full pytest
  passed 81. Coverage includes exact alterations, no source mixing, original
  profile preservation, avoid-list conflicts and authorization checks.
- Ruff lint and formatting, Compose validation and all three frontend tests
  passed. The API and Vite proxy returned matching report and brief results.

## Prompt 04 verification

Demo results with the frozen MiniLM topic mapper, 12,397 TRAIN posts,
2,227 TUNING posts and 2,176 FINAL_TEST posts follow. Error and width
columns are in raw performance units and cover FINAL_TEST.

| Context | TUNING coverage | FINAL_TEST coverage | MAE | RMSE | Mean width |
| --- | ---: | ---: | ---: | ---: | ---: |
| History only, served by API | 80.06% | 75.78% | 4,214.14 | 14,204.93 | 8,238.90 |
| Known caption and schedule | 80.06% | 77.57% | 4,154.49 | 14,178.35 | 8,924.36 |

- Both contexts passed the strict overall 75–85% band. The final draft
  run uses a separate four-week slope anchored at the scheduled time.
  An earlier preliminary result used the last observation as the only anchor.
- Offline pytest passed 48 tests with 23 live checks skipped. The full
  suite passed 71, including leakage, interval ordering across all 16,800
  posts in each context, save/reload parity and role checks.
- Ruff lint and format, dependency checks, Compose validation and three
  frontend tests passed. Both forecast paths and the evaluation report
  returned matching results via the API and Vite proxy. The 24-character
  artifact filename prefix avoids the Windows test-path length limit.

## Prompt 03 verification

The unchanged DEMO_SEED CSV provided 12,397 TRAIN captions. All 60 topics
qualified on January 4, 11, 18 and 25 and February 1, 2025 at 12:00 UTC.
MiniLM five-date FINAL_TEST averages follow. MAE is in posts per four weeks.

| Method | Precision@10 | Recall@10 | NDCG@10 | MAE | MAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| ARIMA | 0.640 | 0.640 | 0.706 | 2.63 | 16.75% |
| Damped Holt | 0.520 | 0.520 | 0.611 | 2.91 | 18.40% |
| MA8 | 0.400 | 0.400 | 0.452 | 3.15 | 19.79% |
| Last month's fastest growers | 0.040 | 0.040 | 0.066 | 7.14 | 43.12% |
| Random choice, 100 seeds | 0.165 | 0.165 | 0.170 | 3.84 | 23.33% |

- ARIMA beat both baselines on all five metrics at every demo date. The
  TF-IDF fallback averaged 0.600 ARIMA Precision@10. The optional Prophet
  adapter also completed five TUNING dates in a separate output directory.
- Offline pytest passed 40 checks and skipped 22 service checks. Full
  PostgreSQL and Redis pytest passed 62. Ruff lint and formatting passed.
- All three routes returned matching snapshots through FastAPI and Vite.
  All three frontend tests passed. Dependency compatibility and Compose
  configuration checks passed. Git ignores generated models and reports.

## Prompt 02 verification

| Local check | Result |
| --- | --- |
| Offline pytest | 30 passed, 21 live checks skipped |
| Full pytest with live dependencies | 51 passed, including migration round trips, CLI and Admin API |
| Frontend regression | 3 Vitest tests passed |
| Ruff lint and format | Passed |
| Repeat imports | One 12,000-row test snapshot, zero additional posts on API and reordered CLI retries |
| Temporal boundaries | Exact cutoffs and adjacent microseconds tested, withheld rows rejected before fitting |
| Default DEMO_SEED | 320 creators, 45–60 posts each, 16,800 posts, 72 topics, 14 months, 80 creators per archetype |
| Demo split sizes | 12,397 TRAIN, 2,227 TUNING and 2,176 FINAL_TEST |
| Development PostgreSQL | Migration at head, no drift, zero benchmark datasets or posts, zero temporary databases remaining |
| Local API and Vite proxy | Both returned 401 for anonymous ingestion and 200 for health |

## Prompt 01 verification

| Local check | Result |
| --- | --- |
| Migration round trip | Upgrade, downgrade to base, upgrade to head and Alembic check passed in an isolated PostgreSQL database |
| Development database | 11 application tables, no schema drift, zero users, no temporary test databases left |
| pytest with RUN_INTEGRATION=1 | 30 passed, including 4 roles, concurrent rotation, revocation, TOTP, reset adapter, consent and source separation |
| Offline pytest | 12 passed and 18 live tests skipped |
| Ruff check and format | Passed |
| Docker API and Vite proxy | Both returned 200 for health, 401 for anonymous account access and 403 for admin registration |
| Frontend regression | 3 Vitest tests passed with the live proxy |

## Prompt 00 verification on 2026-12-24

| Local check | Result |
| --- | --- |
| pytest with live services | 11 passed, including imports, health and environment setup |
| Vitest with live proxy | 3 passed |
| TypeScript and Vite production build | Passed |
| Ruff check and format, ESLint and Prettier | Passed |
| Compose core build and startup | Five services running, HTTP 200 through Vite |
| PostgreSQL outage | HTTP 503 with Redis still available |
| Alembic current | Connected successfully, no revisions yet |
| ARQ diagnostic | Job returned the same stream length as direct Redis XLEN |
| Browser | Verified loading, outage, manual refresh, narrow layout and recovery |

## Known bugs and open items

Prompt 16 has no known blocking defect in the tested local demo. The
following limits affect deployment and interpretation.

- History-only MID coverage was 69.13% on FINAL_TEST. Both NANO TUNING
  slices were 85.80%. Spike recall was 84.38% vs 98.96% for Largest Jump.
  The separate synthetic validation above investigated these weaknesses.
  Recheck them with official data. Keep the final holdout read-only.
- The official CSV, approved social providers, live signal publisher,
  merchant checkout and payments still need independent validation. No
  billing or payout service is configured. Notifications and optional AI
  personalization store preferences. External delivery is unavailable.
- Run history starts with the new publisher. Older snapshots expose the
  last file publication time and sample outputs. Empty workspaces have no
  plan or TrustGate activity. Drift alerts measure relative error, not a
  statistical distribution-shift test.
- Team invites are for existing organization accounts and assign in-app
  responsibilities. They do not grant access to a client's private data.
  Support and deletion requests enter the admin queue. Linked records may
  require a retention review. The export covers the displayed account and
  recent history. It is not a complete archive of downstream systems.

No known blocker in the tested Prompt 15 flows. A real allocation still
requires eligible applicants, active consent, synced accounts and trusted
campaign signals, TUNING weights and account forecasts. Production validation
of the publisher and signed merchant checkout remains open. Live campaigns
require a verified product and an HTTPS destination. No live campaign was
activated. See the [input contract](docs/CAMPAIGNS.md#live-input-contract).

No known blocking defect in the tested Prompt 14 flows. No real product
was verified. The assistant performs local text and document checks.
Supplemental evidence requires manual review. Uploads still need malware
scanning and a retention policy before production. Information requests
are in-app only. Unsaved form data is lost on reload.

No known blocking defect in the tested Prompt 13 paths. Live provider
authorization and a live Influencer Intel artifact still need verification.
Unavailable metrics and offer terms remain empty. The API checks consent
on each read. An open passport refreshes every 15 seconds. A downgrade
requires resolving any agency-owned social accounts first.

Prompt 12 has no known blocking issue in local tests. Only the demo forecast
snapshot is available. It supplies no related brands or products. Topic
categories are keyword filters over frozen labels. The official benchmark,
live social providers, advertiser feeds and real purchase activity still
need validation. Some connector failures record only a status code. The UI
reports that limitation. Graph results are bounded and may require expansion.
The ad comparison covers up to 250 advertiser and platform pairs.

Prompt 11 has no known blocking issue in local tests. A real Google client
and provider session are still required for live validation. Password reset
email delivery remains disabled. The terms, privacy copy and contact channel
need production review. Prompt 13 added organization-owned OAuth connections.
Spending is labeled as allocated budget. Prompt 16 implemented the remaining
screen routes and expanded Settings.

Prompt 10 has no known blocking defect in the tested local flows. Real
campaigns still need a trusted publisher of live campaign signals, validated
weights and OAuth forecasts, verified products and authorized applicants.
No merchant secret was configured and no live purchase or payout was made.
CPA and ROAS use allocated cost. Modeled attribution remains empty without
an independent source. Audience overlap uses age distributions as a proxy.
Hindsight uses observed same-window posts for alternative slots and omits
the score when feasible outcomes are missing. Live checkout and provider
validation remain open.

Prompt 09 passed the tested local workflows. No live provider access was
available. Real app approval, redirect registration, granted permissions,
provider-specific expiry and remote revocation still need live validation.
LinkedIn requires manual upstream disconnection. Recent-window sync does
not backfill all history. Previously synced posts remain in storage after
disconnect. Account-level erasure and retention policies remain open.
Production frozen topic assignments and calibrated OAUTH_VERIFIED forecasts
require a live model publisher. Until available, the API leaves these
results empty. Existing demo and benchmark models remain isolated.

Prompt 08 has no known blocking defect in the tested flows. Screening
uses local rules on structured data and short UTF-8 spec sheets. PDFs,
images, certification authenticity, public reputation and lab testing
need human or external verification. No real product was verified.
Before accepting production uploads, add malware scanning and define
evidence retention and key rotation. Campaign IDs are brand-scoped
references pending a dedicated campaign registry. Commission records
do not execute payments. Prompt 14 added the review and testing workspaces.

Prompt 07 has no known blocking defect in the tested paths. The live
Meta connector still needs authorized access and search terms for an
end-to-end provider check. The worker consumes existing authorized social
records. Live provider access, real campaign observations and compatible
caption embeddings remain external inputs. Ripple confidence and alert
thresholds are review heuristics. Revocations take effect on the next
successful refresh. Neo4j and PostgreSQL commit separately and can temporarily
diverge after an interrupted run. Full projection refresh cost and job-log
retention need review at production volume.

Prompt 06 passed the tested constraints. The substantial hindsight regret
and single replay origin limit confidence in realized performance. No
revenue, actual campaign spend or official competition data was supplied.
The return measure uses post performance per INR. Aggregated estimates
have no joint coverage guarantee. The latency checks are local examples.
Dataset-scoped custom cards were tested with fixtures. No private rates
were supplied and no live account mapping is assumed. Payment execution
and critical-block overrides are outside the implemented workflow.

Prompt 05 passed on the local synthetic benchmark. The calibration uses
balanced synthetic alterations. Trust Risk signals warrant contextual
review and do not establish intent. Spike recall and false alarms on
unaltered histories remain open areas for validation. The brief scorer
uses language overlap, with limited support for synonyms and no verified
audience demographics. Official and production performance remain unknown.

Prompt 04 passed overall on DEMO_SEED. History-only FINAL_TEST coverage
for MID creators was 69.13%, below the target band. Investigate using new
validation data before relying on subgroup coverage. Calibration cannot
guarantee future performance under temporal drift. The CSV has no metric
availability timestamps, so the model assumes earlier results are known
before later posts. Official competition and production accuracy remain
unknown. The optional XGBoost comparator was omitted.

No known blocking defect in tested Prompt 03 paths. The official competition
CSV is still pending. Demo scores do not establish performance on real data.
Intervals use a normal approximation and their empirical coverage is unknown.
CSV inputs contain no brand links. Topic details report this limitation.
Refresh the snapshot offline after input changes. Prophet needs permission
to execute Stan. Its Windows sandbox run failed and the host run passed.

No known blocking defect in the tested Prompt 02 scope. Official competition
quality is unknown until a CSV is supplied. The current importer accepts up to
32 MiB and 150,000 input rows. Future agent training and feature transforms
must use the guarded training path. Direct SQL or an unwrapped external trainer
does not inherit the Python guard. The demo is for development and tests only.

No known blocking defects in the tested Prompt 01 scope. Password recovery
is an issuance stub. The default adapter sends no mail and there is no reset
redemption endpoint. Email verification delivery and TOTP recovery remain
open. OAuth synchronization and passport permissions were added in Prompt 09.
Post isolation applies to the application ORM. Raw database access requires
separate controls. The local database role is for development only.

**Local restart issue resolved on 2026-12-24.** Windows PostgreSQL 19
occupied port 5433. The project now publishes PostgreSQL on `127.0.0.1:15432`
and uses `postgres:5432` inside Docker. Updated Compose, the local and example
environment files, and setup notes. Existing credentials and Windows database
services were preserved. No new software was needed.

After a normal stop and startup with the saved configuration, all five core
services were running. Both the direct API and frontend proxy returned HTTP
200. Alembic connected, the ARQ worker health check passed, and all 11 Python
and 3 frontend tests passed. The frontend build and formatting checks passed.

The optional graph profile was first exercised with a live database in Prompt 07.
The GitHub Actions workflow has not run remotely. Local validation used
Python 3.13 and Node.js 24. The host server already on port 5432 was left alone.

## Next task

All 17 planned prompts have been implemented. Follow the staging checklist
above when the official CSV and approved provider credentials arrive.
Preserve the demo and synthetic reports. Before production rollout, confirm
external publisher and merchant delivery against the deployed integrations.

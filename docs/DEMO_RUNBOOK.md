# Spend It Right · Demo and competition audit

Use three separate sources during the presentation. The offline benchmark
uses **Demo Seed**. The automated campaign uses **temporary test accounts**
and synthetic fixtures. The live workspace shows only records available
to the signed-in user. No official competition result, private advertiser
data, merchant revenue or product safety certification is claimed.

## Prepare the local services

From the project root in PowerShell, use the existing environment and
Docker Desktop. For a new checkout follow [local setup](../PROJECT_STATUS.md#local-setup)
first. Preserve the original credentials when reusing volumes.

```powershell
docker compose up -d --wait postgres redis
docker compose build backend workers frontend
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up -d --wait backend workers frontend
docker compose exec backend alembic -c backend/alembic.ini check
docker compose exec workers arq workers.main.WorkerSettings --check
curl.exe -fsS http://127.0.0.1:5173/api/v1/health
```

Expect a healthy response, PostgreSQL on host port 15432 and the frontend
on 5173. Use the same browser host throughout. Use an existing admin or
provision one interactively with
`docker compose exec backend python -m backend.scripts.create_admin`.
Keep passwords and second-factor setup keys off screen.

## Six-minute walkthrough

1. **Open the dashboard and identify the source.** Sign in as a brand.
   Open [AI Command Center](http://127.0.0.1:5173/ai-command-center).
   Point out the six cards and the human approval rule. Expand a prediction
   history. A published model and a synchronized social account are different
   sources. Unavailable data remains visibly unavailable.
2. **Compare models.** Select each Trend Scout date and compare ARIMA with
   the previous-month and 100-seed random baselines. Inspect Influencer Intel
   coverage and pinball losses. Show the mid-tier coverage alert. Use the
   Campaign Auditor tab to compare all three integrity challenges. A spike is
   an irregularity signal requiring review.
3. **Rehearse the Gaming Headset flow.** Run the isolated test below. It
   creates temporary identities, submits the product, records seven human
   check outcomes and generates a limited passport. Only two fixture
   documents are verified. Independent testing remains incomplete.
   The brand creates a ₹10,00,000 draft. Creators apply and grant consent
   before matching because the API requires both. Creator D has an injected
   fivefold spike. The test checks rejection and all allocation limits at
   ₹10,00,000 and ₹6,00,000, then approves and activates separately.
4. **Follow measurement.** The same test requests and ships a sample,
   confirms receipt and submits an unpaid review. It verifies disclosure
   separately for each paid post, visits the UTM redirect, signs a test
   purchase, and passes two creator-submitted replies through the graph
   worker. It checks the attribution totals, autopsy, regret and a fresh
   optimization excluding one selected creator. The test removes its own
   database and never populates the live dashboard.
5. **Show oversight.** In a separate admin session open
   [Admin Operations](http://127.0.0.1:5173/admin/operations). Review
   health, integrations, verification, audit events and prediction errors.
   Use CSV validation only with an authorized official file. Importing does
   not train a model. Never import a demo file into the competition tables.
6. **Show role boundaries.** Compare [Settings](http://127.0.0.1:5173/settings)
   as a brand and creator. Show Team & Access for a brand and consent
   controls for the creator. Open the admin URL as the creator to show 403.
   Avoid destructive actions during the presentation.

## Run the isolated campaign

Use the repository virtual environment, test dependencies and running
PostgreSQL and Redis. The test database role must be able to create
temporary databases. No live ad, social or merchant credentials are needed.

```powershell
$env:RUN_INTEGRATION = "1"
.venv\Scripts\python.exe -m pytest -v tests/backend/test_headset.py
```

This is an integration test of real application logic with a controlled
publisher fixture. It uses one known gaming topic, ARIMA weekly forecasts,
CatBoost quantiles and CQR on prior histories, a fitted integrity ensemble,
brief alignment and a small risk-weight grid on pre-campaign observations.
The full multi-topic, two-context and 27-weight benchmark runs separately.
To use real campaigns, follow the [live publisher and merchant contract](CAMPAIGNS.md).
Never copy these test forecasts into the live mounts.

## Reproduce the competition checks

Run the following with the Python dependencies from project setup and the
optional MiniLM requirements installed. Use the fixed-seed CSV. If missing,
generate it with `.venv\Scripts\python.exe -m ml_engine.data.synthetic_benchmark`.
For a fresh machine the first MiniLM run needs the pinned model downloaded.
The isolated output folder protects existing published reports.

```powershell
$root = ".cache/audit16"
foreach ($module in "agents.trend_scout","agents.influencer_intel","agents.campaign_auditor","planner.tune_weights") {
    .venv\Scripts\python.exe -m "ml_engine.$module" data/synthetic/demo_seed.csv --demo --root $root
    if ($LASTEXITCODE) { throw "Benchmark failed in $module" }
}
.venv\Scripts\python.exe -m scripts.audit_demo $root
```

For a new checkout without published reports, use the individual [agent setup
commands](../PROJECT_STATUS.md#trend-scout-setup) to publish the demo snapshots
in the standard artifact directories. The app reads reports on demand.
Keep `BENCHMARK_CSV` and `OAUTH_VERIFIED` separate from these files.

## Regression suite

```powershell
docker compose --profile graph up -d --wait neo4j
$env:RUN_INTEGRATION = "1"
$env:RUN_NEO4J = "1"
.venv\Scripts\python.exe -m pytest -q --tb=short
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
python -m pip --python .venv check
npm.cmd --prefix frontend run test
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run format:check
npm.cmd --prefix frontend run build
```

When using the default PostgreSQL graph backend, stop the optional test
service with `docker compose --profile graph stop neo4j` and clear
`RUN_NEO4J` before running core-only tests. See the
[latest results](../PROJECT_STATUS.md#prompt-16-verification) for measured
values and caveats. A successful synthetic run does not establish expected
business returns, live provider readiness or official competition ranking.

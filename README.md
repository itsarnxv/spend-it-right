# Spend It Right

[Final jury audit and five-minute walkthrough](docs/FINAL_JURY_AUDIT.md)

Sign in before opening agent data. API clients must send a bearer token, including for demo reports. Official benchmark reports require an admin account.
AI-powered Influencer Marketing Intelligence Platform

See the [demo walkthrough](docs/DEMO_RUNBOOK.md) for the isolated Gaming
Headset campaign, [audit results](PROJECT_STATUS.md#prompt-16-verification)
for benchmark metrics and limitations, and the [frontend guide](docs/FRONTEND.md)
for role-specific access across all 25 screens.

## Local development

Install Docker Desktop with Linux containers and Python 3.11 or newer.
From the repository root, run the following commands.

```sh
python scripts/setup/init_env.py
docker compose up --build -d --wait
docker compose exec backend alembic -c backend/alembic.ini upgrade head
```

Open the [landing page](http://127.0.0.1:5173), the
[status page](http://127.0.0.1:5173/status), the
[health endpoint](http://127.0.0.1:8000/api/v1/health) or the
[FastAPI docs](http://127.0.0.1:8000/docs). Use `docker compose logs -f` for logs
and `docker compose down` to stop the stack while keeping its data.
The optional graph service starts with `docker compose --profile graph up -d neo4j`.

PostgreSQL is available to host tools at `127.0.0.1:15432`. If you created
your `.env` before the port change, update only the port in `DATABASE_URL`
from 5433 to 15432. The setup script preserves existing settings.

The API supports four roles. Use the [authentication guide](backend/README.md)
for login, 2FA, session management, local tests and administrator provisioning.
See the [frontend guide](docs/FRONTEND.md) for role selection, onboarding,
optional Google sign-in and the role-specific overview. Screen permissions
are maintained in the [RBAC matrix](docs/RBAC_MATRIX.md).
See the [TrustGate guide](docs/TRUSTGATE.md) for evidence submission,
administrator decisions, unpaid sample reviews and agency workflows.

For the Admin upload endpoint, competition CSV checks, demo generation and
leakage-safe training inputs, see the [benchmark guide](docs/BENCHMARKS.md).

The [Trend Scout guide](docs/TREND_SCOUT.md) covers local forecasting, the
five-date evaluation and the [top topics API](http://127.0.0.1:8000/api/v1/agents/trend-scout/trends/top).
Build the offline snapshot first. A fresh checkout has no forecasts.

Use the [Influencer Intel guide](docs/INFLUENCER_INTEL.md) to generate
creator forecasts from the same CSV and frozen topics. Check
[interval coverage](http://127.0.0.1:8000/api/v1/agents/influencer-intel/evaluation)
for both available prediction contexts.

The [Campaign Auditor guide](docs/CAMPAIGN_AUDITOR.md) includes a sample
brief, history evidence and the [alteration benchmark](http://127.0.0.1:8000/api/v1/agents/campaign-auditor/evaluation).

After generating all three agent snapshots, follow the
[Spending Planner guide](docs/SPENDING_PLANNER.md) to validate weights,
compare budgets and review a recommendation before approval.

The [marketing intelligence guide](docs/INTELLIGENCE.md) covers the
scheduled worker, public ad imports, campaign tracking, graph exploration
and ripple evidence. The local graph uses PostgreSQL by default.

See [Social Connect](docs/SOCIAL_CONNECT.md) for OAuth registration,
background sync, creator passports and organization-specific grants.
Local development works without provider keys.

See [Campaign execution and attribution](docs/CAMPAIGNS.md) for campaign
approval, deliverables, signed webhooks, analytics and counterfactuals.
Live planning requires authorized inputs from a trusted model publisher.

For host development, tests, and project progress, see
[PROJECT_STATUS.md](PROJECT_STATUS.md). See also the
[architecture decisions](docs/ARCHITECTURE_DECISIONS.md) and
[API conventions](docs/API_CONVENTIONS.md).

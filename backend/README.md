# Backend guide

Run commands from the repository root. For a new checkout, use the
[root setup instructions](../README.md) first. The health endpoint checks
connectivity only. Apply the database migration before using authentication.

```sh
docker compose exec backend alembic -c backend/alembic.ini upgrade head
docker compose exec backend alembic -c backend/alembic.ini current
docker compose exec backend alembic -c backend/alembic.ini check
```

The expected head is `001_core_schema`. The downgrade removes the application's
tables. The automated round trip uses a newly created temporary database.
Do not downgrade a database containing accounts or other data you want to keep.

## First administrator

Run `docker compose exec backend python -m backend.scripts.create_admin` in an
interactive terminal. With the host virtual environment activated, use
`python -m backend.scripts.create_admin`. Enter a new email address and type
the password twice at the hidden prompts. Credentials are never command-line
arguments. Existing accounts cannot be promoted by this command.

## Trying the API

Open [FastAPI docs](http://127.0.0.1:8000/docs). All paths below use the
`/api/v1` prefix. Use one host consistently to keep cookie and origin rules
predictable. Use the request body editor for credentials, never query strings.

| Method and path | Input and behavior |
| --- | --- |
| POST `/auth/register` | Send `email`, a 12–128 character `password`, and `role` set to BRAND or INFLUENCER. AGENCY and ADMIN return 403. |
| POST /admin/provision-agency | Admin only. Supply email, full_name, optional employee_department and temporary_password (12–128 characters including uppercase, lowercase, a digit and a symbol). Returns 201 and writes an audit event. |
| GET /admin/agencies | Admin-only directory of internally provisioned verification officers. |
| POST `/auth/login` | Send `email`, `password` and, if enabled, six-digit string `totp_code`. The response provides a bearer token and sets an HttpOnly cookie. |
| POST `/auth/refresh` | Send the cookie with an empty body. Replace the access token and let the browser store the rotated cookie. Serialize refreshes across tabs. |
| POST `/auth/logout` | Send the access token with an empty body. Revokes this session and clears the cookie. |
| GET `/auth/sessions` | Lists active sessions for the caller, including the current session indicator, login IP and user agent. |
| DELETE `/auth/sessions/{id}` | Revokes a session belonging to the caller. Other users' sessions return 404. |
| POST `/auth/forgot-password` | Send `email`. Returns a generic 202. The development adapter sends no mail. Reset redemption is outside this stub. |
| POST `/auth/2fa/setup` | Send the current password in `password`. Import the returned private provisioning URI into an authenticator. Setup expires after ten minutes. |
| POST `/auth/2fa/verify` | Send the six-digit string `code` from the same authenticated session. Enables TOTP and revokes other sessions. Wait for a fresh code before the next login. |
| GET `/users/me` | Returns account settings and public authentication flags. |
| PATCH `/users/me/settings` | Change `timezone` (IANA) or `language` (such as en or en-US). |
| PATCH `/users/me/onboarding` | Update at least one field from the caller's own profile type. Returns the account. |
| GET `/brands/me` | Brand-only access to the caller's brand profile. |
| GET `/admin/users/count` | Admin-only account count. |

Registration, login and forgot-password are public. Refresh uses the cookie.
All other routes in this table require the bearer access token. In FastAPI
docs, use **Authorize** with the access token from your own login response.
The health check remains public.

### Onboarding fields

- BRAND accepts `company`, `industry` and an HTTP(S) `website`.
- INFLUENCER accepts `niche`, `location`, a `languages` list, a `custom_rates`
  object mapping labels to nonnegative numbers, and PRIVATE or PUBLIC `visibility`.
- AGENCY accepts a `services` list and a `commission_default` percentage from
  0 to 100 with up to two decimal places.
- ADMIN has no onboarding profile. No profile accepts a role or another user's ID.

## Verification

Use Python 3.13 with `python -m pip install -r backend/requirements-dev.txt`
in the project virtual environment. Run `pytest` for offline checks. With
local PostgreSQL and Redis running, set `$env:RUN_INTEGRATION="1"` in PowerShell
or `export RUN_INTEGRATION=1` in a POSIX shell and rerun `pytest`.

The test database user needs CREATE DATABASE privileges. The test fixture
uses a unique database name and drops only the database it created. Test
secrets are ephemeral. The tests use an in-process email adapter and do not
send external messages. See [security decisions](../docs/SECURITY.md).

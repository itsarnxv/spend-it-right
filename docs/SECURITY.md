# Authentication and authorization

## Credentials and recovery

Passwords use Argon2id with 64 MiB of memory, three iterations and two lanes.
Hashing and verification run off the event loop. The login handler verifies a
dummy hash when there is no matching user. See the
[OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#argon2id).

The API returns a generic 202 for valid reset requests. Account lookup and
token generation run after the response. Each new request invalidates earlier
reset digests for that user. Only a purpose-specific HMAC digest and a
15-minute deadline are stored. The default adapter discards the token. A real
mail provider, redemption flow and delivery monitoring remain future work.
See the [OWASP recovery guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

TOTP setup requires the user's password and expires after ten minutes. The
pending secret is bound to the requesting session. Successful verification
revokes other sessions and enables login checks with a 30-second step,
one adjacent step on either side and a stored counter to prevent reuse.
See [RFC 6238, section 5.2](https://www.rfc-editor.org/rfc/rfc6238.html#section-5.2).

Use `encrypt_field` and `decrypt_field` for private tokens. A fresh 12-byte
nonce prefixes each AES-256-GCM ciphertext. The required context string must
identify both the record and the field, such as `social:{id}:access`. TOTP
uses this helper today. Future OAuth integrations must apply it before
assigning the binary columns. See the
[cryptography AESGCM documentation](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM).

## Sessions

Signed access tokens expire in ten minutes. The API checks the expected
algorithm, issuer, audience, subject, session ID, token type and timestamps.
Every protected call resolves the active user, role and session from PostgreSQL.

A login establishes a 30-day absolute session lifetime. An opaque, random
refresh token lives in an HttpOnly, SameSite=Strict host cookie scoped to
`/api/v1/auth`. The API compares its HMAC digest, serializes rotations with
database locks and revokes the session if an old token is presented again.
Clients must coordinate refreshes across tabs. See the rotation pattern in
[RFC 9700, section 4.14.2](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14.2).

Each authentication action has a separate Redis rate limit where applicable.
Requests to auth routes with a mismatched browser origin are rejected. Use
HTTPS and set `COOKIE_SECURE=true` outside local development. Plain HTTP
cookies are allowed only on loopback when this switch is off. Keep bearer
tokens in memory and keep passwords, provisioning URIs and all tokens out of
URLs and logs. SQLAlchemy hides bind parameters. Request validation responses
omit submitted values. Audit events record actions and identifiers only.

## Authorization and data boundaries

Use `require_roles([Role.BRAND])` as a FastAPI dependency. Check
`require_creator_access` with the resource owner's ID from the database.
Pass `write=True` for changes. Only the creator may write. An active
organization account can read with an unrevoked matching consent scope.
An admin role alone grants no private analytics access.

The API uses a single-source SQLAlchemy session for OAUTH_VERIFIED posts.
Offline callers must use a separate `scoped_session` for DEMO_SEED or
BENCHMARK_CSV. ORM reads are filtered and cross-source writes are rejected.
Raw SQL and independently created database connections are outside that
application guard. Isolate database credentials and ingestion jobs before
loading any production data.

## Deployment boundaries

Compose is for loopback development. Use separate least-privilege database
credentials for migrations and the runtime before deployment. Configure trusted
proxy headers and per-client rate limits at the ingress. The local Vite proxy
can make several callers share one apparent IP. Store the three independent
secrets in a secret manager and plan key rotation before live OAuth onboarding.
Changing the AES key without re-encryption makes existing secrets unreadable.
The current implementation has no email verification delivery, TOTP recovery
or provider connections.

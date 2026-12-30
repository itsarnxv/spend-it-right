"""Optional Google identity sign-in, bound to a one-time browser challenge."""

import hmac
import secrets

import jwt
from fastapi import HTTPException, Request, Response
from pydantic import Field, SecretStr
from starlette.concurrency import run_in_threadpool

from backend.app.core.permissions import unauthorized
from backend.app.schemas.auth import Code, StrictBody
from backend.app.services.authentication.sessions import cookie_secure, same_site

KEYS = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=5)
COOKIE = "sir_google_challenge"


class GoogleCredential(StrictBody):
    credential: SecretStr = Field(min_length=1, max_length=8192)
    totp_code: Code | None = None


class GoogleLink(GoogleCredential):
    password: SecretStr = Field(min_length=1, max_length=128)


def configured(request):
    client = request.state.security.google_login_client_id
    if not client:
        raise HTTPException(503, "Google login not configured")
    return client


async def challenge(request: Request, response: Response):
    client = configured(request)
    browser = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    await request.state.redis.set("sir:google:" + browser, nonce, ex=600)
    response.set_cookie(
        COOKIE,
        browser,
        max_age=600,
        path="/api/v1/auth/google",
        secure=cookie_secure(request),
        httponly=True,
        samesite=same_site(request),
    )
    return {"client_id": client, "nonce": nonce}


def verify(raw, client):
    if jwt.get_unverified_header(raw).get("alg") != "RS256":
        raise unauthorized()
    key = KEYS.get_signing_key_from_jwt(raw)
    return jwt.decode(
        raw,
        key.key,
        algorithms=["RS256"],
        issuer=["accounts.google.com", "https://accounts.google.com"],
        audience=client,
        options={"require": ["sub", "exp", "iat", "iss", "aud", "nonce"], "strict_aud": True},
    )


async def subject(request: Request, body: GoogleCredential):
    client = configured(request)
    cookie = request.cookies.get(COOKIE)
    if not cookie or len(cookie) != 43:
        raise unauthorized()
    nonce = await request.state.redis.getdel("sir:google:" + cookie)
    if not nonce:
        raise unauthorized()
    try:
        claims = await run_in_threadpool(verify, body.credential.get_secret_value(), client)
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Google key service unavailable") from None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise unauthorized() from None
    if (
        claims.get("email_verified") is not True
        or not claims["sub"]
        or len(claims["sub"]) > 255
        or not isinstance(claims["nonce"], str)
        or not hmac.compare_digest(claims["nonce"].encode(), nonce)
    ):
        raise unauthorized()
    return claims["sub"]

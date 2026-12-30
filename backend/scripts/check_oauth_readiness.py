"""Read-only OAuth preflight. No provider calls or credential output."""

import asyncio
import base64
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException, Request, Response
from pydantic import SecretStr

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.api.v1.social import callback, state_key
from backend.app.config import EncryptionSettings
from backend.app.connectors import PROVIDERS, SocialSettings
from backend.app.connectors.base import Tokens
from backend.app.models import Platform
from backend.app.services.social import read_tokens, store_tokens

ROOT = Path(__file__).resolve().parents[2]

ALIASES = {
    Platform.YOUTUBE: ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"),
    Platform.INSTAGRAM: ("META_APP_ID", "META_APP_SECRET"),
    Platform.TIKTOK: ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
}


def require(condition):
    if not condition:
        raise RuntimeError("OAuth preflight failed")


async def check_state(provider, state):
    cookie = secrets.token_urlsafe(48)
    original = state_key(provider, state, cookie)

    class LocalState:
        pending = {original: json.dumps({"creator": str(uuid4())})}

        async def getdel(self, key):
            return self.pending.pop(key, None)

    cache = LocalState()

    async def attempt(token, binding, blocked):
        request = Request(
            dict(
                type="http",
                query_string=("state=" + token).encode(),
                headers=[(b"cookie", f"sir_oauth_{provider}={binding}".encode())],
                state={"redis": cache, "security": SimpleNamespace(environment="production")},
            )
        )
        try:
            result = await callback(
                provider.value, request, Response(), None, state=token, error="denied"
            )
        except HTTPException as e:
            require(blocked and e.status_code == 400)
        else:
            require(not blocked and result["status"] == "DENIED")

    await attempt(secrets.token_urlsafe(48), cookie, True)
    await attempt(state, secrets.token_urlsafe(48), True)
    await attempt(state, cookie, False)
    await attempt(state, cookie, True)


async def check():
    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    settings = SocialSettings(_env_file=ROOT / ".env")
    vault = EncryptionSettings(_env_file=ROOT / ".env")
    account = SimpleNamespace(id=uuid4())
    values = Tokens(secrets.token_urlsafe(48), secrets.token_urlsafe(48))
    store_tokens(account, values, vault)
    restored = read_tokens(account, vault)
    require(restored.access == values.access and restored.refresh == values.refresh)
    require(values.access.encode() not in account.access_token_encrypted)
    result = {"AES-256-GCM": "PASS", "providers": {}}
    async with httpx.AsyncClient(trust_env=False) as client:
        for provider, aliases in ALIASES.items():
            name = provider.value.lower()
            live = PROVIDERS[provider](settings, client)
            fixture = settings.model_copy(
                update={
                    f"enable_{name}_oauth": True,
                    f"{name}_client_id": secrets.token_hex(12),
                    f"{name}_client_secret": SecretStr(secrets.token_urlsafe(32)),
                }
            )
            adapter = PROVIDERS[provider](fixture, client)
            state, verifier = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
            uri = urlsplit(adapter.get_auth_url(state, verifier))
            query = parse_qs(uri.query)
            require(uri.scheme == "https" and uri.hostname == urlsplit(adapter.auth_url).hostname)
            require(query["state"] == [state] and query["redirect_uri"] == [adapter.redirect])
            require(
                query[adapter.client_key] == [adapter.client_id]
                and query["response_type"] == ["code"]
                and query["scope"] == [adapter.separator.join(adapter.scopes)]
            )
            require(adapter.secret not in uri.query and verifier not in uri.query)
            require(urlsplit(adapter.redirect).path.endswith(f"/api/v1/social/{name}/callback"))
            await check_state(provider, state)
            pkce = provider == Platform.YOUTUBE
            if pkce:
                digest = hashlib.sha256(verifier.encode()).digest()
                expected = base64.urlsafe_b64encode(digest).decode().rstrip("=")
                require(
                    query["code_challenge"] == [expected]
                    and query["code_challenge_method"] == ["S256"]
                )

                # Inspect the outgoing exchange before any network request can be sent.
                class Intercepted(Exception):
                    pass

                async def inspect(request, verifier=verifier):
                    require(parse_qs(request.content.decode())["code_verifier"] == [verifier])
                    raise Intercepted()

                async with httpx.AsyncClient(transport=httpx.MockTransport(inspect)) as local:
                    try:
                        await PROVIDERS[provider](fixture, local).exchange_code("local", verifier)
                    except Intercepted:
                        pass
                    else:
                        raise RuntimeError("Exchange not checked")
            result["providers"][name] = dict(
                aliases={k: bool((env.get(k) or "").strip()) for k in aliases},
                runtime_credentials=live.status,
                enabled=live.enabled,
                callback="explicit" if env.get("SOCIAL_CALLBACK_BASE") else "loopback default",
                authorization_url="PASS (ephemeral credentials)",
                state_cookie_and_replay="PASS",
                pkce="S256 PASS" if pkce else "Not implemented by this adapter",
                portal_review="External verification required",
            )
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(asyncio.run(check()), indent=2))
    except Exception as exc:
        raise SystemExit(
            "OAuth preflight failed (" + type(exc).__name__ + "). Check local settings."
        ) from None

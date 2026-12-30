"""Provision test officers through the same authenticated endpoint as Screen 24."""

import asyncio
import secrets
from uuid import uuid4

from backend.app.schemas.auth import NewAccount
from backend.scripts.create_admin import provision


def create_officer(client, credentials):
    admin = dict(email=f"{uuid4().hex}@example.com", password=secrets.token_urlsafe(24))
    asyncio.run(provision(NewAccount(**admin)))
    token = client.post("/api/v1/auth/login", json=admin).json()["access_token"]
    credentials["password"] += "Ab1!"
    return client.post(
        "/api/v1/admin/provision-agency",
        headers={"Authorization": "Bearer " + token},
        json=dict(
            email=credentials["email"],
            full_name="Test Officer",
            temporary_password=credentials["password"],
        ),
    )

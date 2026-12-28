"""Inject a delivery adapter at app creation. Development performs no delivery."""

from typing import Protocol


class EmailAdapter(Protocol):
    async def send_password_reset(self, email: str, token: str) -> None: ...


class DisabledEmail:
    async def send_password_reset(self, email: str, token: str) -> None:
        pass

"""Provision a new admin with python -m backend.scripts.create_admin."""

import asyncio
import getpass
import sys
import warnings

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.config import Settings
from backend.app.models import Role
from backend.app.schemas.auth import NewAccount
from backend.app.services.authentication.accounts import DuplicateEmail, create_user


async def provision(account: NewAccount):
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await create_user(db, account.email, account.password.get_secret_value(), Role.ADMIN)
    finally:
        await engine.dispose()


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal to protect the password.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    email = input("Administrator email: ")
    password = getpass.getpass("Password (12 to 128 characters): ")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords differ.")
    try:
        account = NewAccount(email=email, password=password)
        asyncio.run(provision(account))
    except ValidationError:
        raise SystemExit("Invalid email or password length.") from None
    except DuplicateEmail:
        raise SystemExit("Email already registered. Existing account unchanged.") from None
    print("Administrator created.")


if __name__ == "__main__":
    main()

"""Create credentials for a new local checkout without printing secrets."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    settings = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in (
        "POSTGRES_PASSWORD",
        "NEO4J_PASSWORD",
        "JWT_ACCESS_SECRET",
        "JWT_REFRESH_SECRET",
        "AES_256_TOKEN_KEY",
    ):
        settings = settings.replace(f"GENERATE_{key}", secrets.token_hex(32))
    try:
        with (ROOT / ".env").open("x", encoding="utf-8") as local:
            local.write(settings)
    except FileExistsError:
        print("Existing .env preserved.")
    else:
        print("Created .env for local development.")


if __name__ == "__main__":
    main()

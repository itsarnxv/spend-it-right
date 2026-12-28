"""Read the authoritative screen table. Reject malformed or incomplete policy at startup."""

import json
import re
from pathlib import Path

from fastapi import Depends, HTTPException, Request

from backend.app.core.permissions import Bearer, current_principal, require_roles
from backend.app.database import DB
from backend.app.models import Role

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = ROOT / "frontend/src/app/navigation/screens.json"


def read_matrix():
    screens = []
    for line in (ROOT / "docs/RBAC_MATRIX.md").read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| \d\d ", line):
            continue
        number, name, paths, brand, creator, agency, admin, _ = [
            s.strip() for s in line.strip("|").split("|")
        ]
        cells = dict(
            zip(
                ("BRAND", "INFLUENCER", "AGENCY", "ADMIN"),
                (brand, creator, agency, admin),
                strict=True,
            )
        )
        for path in re.findall(r"`([^`]+)`", paths):
            roles = [
                key
                for key, cell in cells.items()
                if cell.startswith(("Allow", "Read-Only"))
                or cell == "Full Review"
                or (cell == "Login Only" and path == "/login")
            ]
            screens.append(dict(number=int(number), name=name, path=path, roles=roles))
    if len(screens) != 26 or {s["number"] for s in screens} != set(range(1, 26)):
        raise RuntimeError("Incomplete screen policy")
    return screens


SCREENS = read_matrix()


def permitted(number, role, path=None):
    return any(
        s["number"] == number and (path is None or s["path"] == path) and role in s["roles"]
        for s in SCREENS
    )


def check_screen(number, role, path=None):
    if not permitted(number, role, path):
        raise HTTPException(403, "Screen unavailable")


def screen(number):
    return Depends(require_roles([r for r in Role if permitted(number, r)]))


def public_screen(number, path=None):
    async def guard(request: Request, db: DB, credentials: Bearer):
        if credentials:
            actor = await current_principal(request, db, credentials)
            check_screen(number, actor.user.role, path)

    return Depends(guard)


if __name__ == "__main__":
    SNAPSHOT.write_text(json.dumps(SCREENS, indent=2) + "\n", encoding="utf-8")

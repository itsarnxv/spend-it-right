"""Campaign audits on original histories only, with user-provided brief criteria."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from backend.app.api.v1.trend_scout import authorized_source
from backend.app.core.permissions import Current
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import Platform, SocialAccount
from backend.app.services import showcase
from backend.app.services.campaigns import grants
from ml_engine.agents.campaign_auditor.alignment import BriefScorer
from ml_engine.agents.campaign_auditor.schemas import (
    AuditRequest,
    AuditResponse,
    Evaluation,
    Metadata,
    Profile,
    Snapshot,
)
from ml_engine.data.splits import Source

router = APIRouter(tags=["Campaign Auditor"])
REPORTS = Path(__file__).resolve().parents[4] / "artifacts" / "campaign_auditor"


@lru_cache(maxsize=2)
def _read(path: Path, version: tuple[int, int, int]) -> Snapshot:
    # Offline publication replaces the file atomically. A new version misses the cache.
    return Snapshot.model_validate_json(path.read_bytes())


def load_snapshot(source: Annotated[Source, Depends(authorized_source)]) -> Snapshot:
    path = REPORTS / f"{source}.json"
    try:
        stat = path.stat()
        data = _read(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
    except (OSError, ValidationError):
        raise HTTPException(503, "Campaign Auditor snapshot unavailable for this source") from None
    if data.evaluation.data_source_type != source:
        raise HTTPException(503, "Inconsistent Campaign Auditor snapshot")
    return data


Report = Annotated[Snapshot, Depends(load_snapshot)]


@router.get("/agents/campaign-auditor/evaluation", dependencies=[screen(23)])
def evaluation(data: Report) -> Evaluation:
    return data.evaluation


@router.post("/audit/creators", dependencies=[screen(20)])
@router.post("/agents/campaign-auditor/audit/creators", dependencies=[screen(20)])
async def audit(payload: AuditRequest, data: Report, db: DB, actor: Current) -> AuditResponse:
    """Compare consented demo histories or a single-source benchmark."""
    if showcase.demo(db) and data.evaluation.data_source_type == "DEMO_SEED":
        profiles = data.profiles.copy()
        allowed = await grants(db, actor.user.id)
        for account in await db.scalars(
            select(SocialAccount).where(
                showcase.credential(db),
                SocialAccount.creator_id.in_(allowed),
                SocialAccount.revoked_at.is_(None),
                SocialAccount.platform == Platform.YOUTUBE,
            )
        ):
            signal = (account.audience_json or {}).get("showcase")
            if signal and signal["dataset"] == data.evaluation.dataset_id:
                profiles[str(account.creator_id)] = Profile.model_validate(signal["profile"])
        data = data.model_copy(update={"profiles": profiles})
    if any(key not in data.profiles for key in payload.creator_ids):
        raise HTTPException(404, "One or more creators are unavailable for this source")
    scorer = BriefScorer(payload.brief, data.idf)
    return AuditResponse(
        **data.evaluation.model_dump(include=set(Metadata.model_fields)),
        candidates=[scorer.audit(key, data.profiles[key]) for key in payload.creator_ids],
    )

"""Validated results from reloaded offline models. No caller-supplied model paths."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from backend.app.api.v1.trend_scout import authorized_source
from backend.app.core.screens import screen
from ml_engine.agents.influencer_intel.schemas import CreatorForecast, Evaluation, Meta, Snapshot
from ml_engine.data.splits import Source

router = APIRouter(tags=["Influencer Intel"])
REPORTS = Path(__file__).resolve().parents[4] / "artifacts" / "influencer_intel"


def load_snapshot(source: Annotated[Source, Depends(authorized_source)]) -> Snapshot:
    try:
        data = Snapshot.model_validate_json((REPORTS / f"{source}.json").read_bytes())
    except (OSError, ValidationError):
        raise HTTPException(503, "Influencer Intel snapshot unavailable for this source") from None
    if data.evaluation.data_source_type != source:
        raise HTTPException(503, "Inconsistent Influencer Intel snapshot")
    return data


Report = Annotated[Snapshot, Depends(load_snapshot)]


@router.get("/agents/influencer-intel/evaluation", dependencies=[screen(23)])
def evaluation(data: Report) -> Evaluation:
    return data.evaluation


@router.get("/creators/{creator_id}/forecast")
@router.get("/agents/influencer-intel/creators/{creator_id}/forecast")
def forecast(creator_id: str, data: Report) -> CreatorForecast:
    """Next-post forecast as of the snapshot end, without a planned caption or time."""
    prediction = data.forecasts.get(creator_id)
    if prediction is None:
        raise HTTPException(404, "No forecast for this creator")
    return CreatorForecast(
        **data.evaluation.model_dump(include=set(Meta.model_fields)),
        **prediction.model_dump(),
        usual_views=prediction.usual_result if data.evaluation.metric == "views" else None,
    )

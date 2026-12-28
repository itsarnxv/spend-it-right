from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from backend.app.core.permissions import Current
from backend.app.database import DB
from backend.app.services import copilot_service as service

router = APIRouter(prefix="/copilot", tags=["Copilot"])


@router.get("/status")
async def status(actor: Current):
    settings = service.CopilotSettings()
    return {"configured": settings.configured, "model": settings.model, "role": actor.user.role}


@router.post("/stream")
async def stream(body: service.ChatRequest, actor: Current, db: DB):
    settings = service.CopilotSettings()
    headers = {"X-Accel-Buffering": "no", "Cache-Control": "no-store"}

    def response(events):
        return StreamingResponse(events, media_type="text/event-stream", headers=headers)

    if not settings.configured:
        return response(iter([service.event("error", message=service.MISSING)]))
    try:
        context = await service.snapshot(body, actor, db)
    except HTTPException as exc:
        if exc.status_code in (403, 404):
            return response(
                iter([service.event("delta", text=service.REFUSAL), service.event("done")])
            )
        return response(
            iter([service.event("error", message="Page data unavailable. Please retry.")])
        )
    finally:
        # Release the authentication row lock before waiting for a remote stream.
        await db.rollback()
    return response(service.generate(settings, body, context))

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from backend.app.core.permissions import Principal, require_roles
from backend.app.database import DB
from backend.app.models import Role
from backend.app.services.benchmarks import persist
from ml_engine.data.ingest import MAX_BYTES, read_csv

router = APIRouter(prefix="/admin/benchmarks", tags=["benchmarks"])
UPLOAD = {
    "required": True,
    "content": {
        "multipart/form-data": {
            "schema": {
                "type": "object",
                "required": ["file"],
                "properties": {"file": {"type": "string", "format": "binary"}},
            }
        }
    },
}


@router.post(
    "/ingest",
    openapi_extra={"requestBody": UPLOAD},
    responses={
        422: {"description": "CSV failed validation"},
        413: {"description": "CSV exceeds 32 MiB"},
    },
)
async def ingest(
    request: Request,
    principal: Annotated[Principal, Depends(require_roles([Role.ADMIN]))],
    db: DB,
    dry_run: bool = False,
):
    """Validate one competition CSV. Set dry_run=true to skip persistence."""
    # Authorize before parsing/spooling the multipart body.
    length = request.headers.get("content-length", "")
    if not length.isdecimal():
        raise HTTPException(411, "Content-Length required")
    if int(length) > MAX_BYTES + 65536:
        raise HTTPException(413, "Upload exceeds size limit")
    async with request.form(max_files=1, max_fields=0) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "Provide one CSV in the file field")
        if file.size is None or file.size > MAX_BYTES:
            raise HTTPException(413, "CSV exceeds 32 MiB")
        raw = await file.read(MAX_BYTES + 1)
    dataset = await run_in_threadpool(read_csv, raw)
    result = {"report": dataset.report.to_dict(), "dataset_id": dataset.dataset_id}
    if not dataset.report.valid:
        return JSONResponse(result, status_code=422)
    if not dry_run:
        result.update(await persist(db, dataset, actor_id=principal.user.id))
        await db.commit()
    return result

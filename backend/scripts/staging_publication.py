"""Staging-only trusted producer and versioned serving routes.

The producer pins the manifest digest outside the exported directory.
HTTP callers cannot upload files, supply a digest or choose a path.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.permissions import Principal, require_roles
from backend.app.database import DB
from backend.app.models import Role, SecurityAuditLog
from ml_engine.agents.influencer_intel.features import Batch, History
from ml_engine.agents.influencer_intel.model import QuantileModel
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Split
from ml_engine.data.synthetic_benchmark import generate_csv

Admin = Annotated[Principal, Depends(require_roles([Role.ADMIN]))]
ACTION = "staging.model.promoted"


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


@dataclass(frozen=True)
class Candidate:
    folder: Path
    version: UUID
    trusted_digest: str
    inputs: pd.DataFrame
    expected: np.ndarray

    def load(self):
        manifest = (self.folder / "manifest.json").read_bytes()
        if digest(manifest) != self.trusted_digest:
            raise ValueError("Manifest mismatch")
        meta = json.loads(manifest)
        if meta["version"] != str(self.version) or meta["source"] != "DEMO_SEED":
            raise ValueError("Wrong stage or version")
        models = []
        for name, checksum in meta["checksums"].items():
            blob = (self.folder / name).read_bytes()
            if digest(blob) != checksum:
                raise ValueError("Artifact mismatch")
            regressor = CatBoostRegressor()
            regressor.load_model(blob=blob, format="cbm")
            models.append(regressor)
        from datetime import datetime

        return QuantileModel(
            tuple(models),
            False,
            meta["source"],
            datetime.fromisoformat(meta["end"]),
            meta["adjustment"],
        )


def export(folder):
    data = read_csv(generate_csv(), demo=True)
    ids = sorted({r.record.creator_id for r in data.rows if r.split == Split.TRAIN})[:12]
    groups = {k: History() for k in ids}

    def batch(split):
        rows = tuple(r for r in data.rows if r.split == split and r.record.creator_id in groups)
        features = []
        for row in rows:
            state = groups[row.record.creator_id]
            features.append(state.features(row.record.followers, 0))
            state.posts.append(row.record)
        return Batch(rows, pd.DataFrame(features), pd.DataFrame())

    model = QuantileModel.fit(batch(Split.TRAIN), with_draft=False).calibrate(batch(Split.TUNING))
    inputs = pd.DataFrame([h.features(h.posts[-1].followers, 0) for h in groups.values()])
    version = uuid4()
    checksums = {}
    for name, regressor in zip(("q10.cbm", "q50.cbm", "q90.cbm"), model.regressors, strict=True):
        regressor.save_model(str(folder / name))
        checksums[name] = digest((folder / name).read_bytes())
    manifest = json.dumps(
        dict(
            version=str(version),
            source=model.source,
            dataset=data.dataset_id,
            end=model.end.isoformat(),
            adjustment=model.q_hat,
            checksums=checksums,
            model="CatBoost-CQR",
        )
    ).encode()
    (folder / "manifest.json").write_bytes(manifest)
    return Candidate(folder, version, digest(manifest), inputs, model.predict(inputs))


def routes(package):
    router = APIRouter(prefix="/api/v1/staging")
    active = None

    @router.post("/models/{version}/promote")
    async def promote(version: UUID, admin: Admin, db: DB):
        nonlocal active
        if version != package.version:
            raise HTTPException(404, "No trusted candidate")
        try:
            verified = package.load()
        except (OSError, ValueError):
            raise HTTPException(409, "Package integrity check failed") from None
        db.add(
            SecurityAuditLog(
                actor_id=admin.user.id,
                action=ACTION,
                resource_type="model",
                resource_id=version,
                metadata_json={
                    "sha256": package.trusted_digest,
                    "source": "DEMO_SEED",
                    "from": "candidate",
                    "to": "active",
                },
            )
        )
        await db.commit()
        active = verified
        return {"status": "active", "version": version}

    @router.get("/predict/{index}")
    def predict(index: int, admin: Admin):
        if active is None:
            raise HTTPException(409, "No active model")
        if index < 0 or index >= len(package.inputs):
            raise HTTPException(404, "Unknown validation input")
        values = active.predict(package.inputs.iloc[[index]])[0]
        return dict(version=package.version, source=active.source, interval=values.tolist())

    return router

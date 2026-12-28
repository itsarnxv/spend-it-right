"""Save small source-specific run summaries alongside the published snapshots."""

from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import AwareDatetime, BaseModel, Field

from ml_engine.data.splits import Source


class Publication(BaseModel):
    source: Source
    dataset_id: str
    published: AwareDatetime
    result: str = Field(max_length=1500)


def record(path: Path, snapshot, summary: str):
    report = snapshot.evaluation
    folder = path.parent / "history" / report.data_source_type
    folder.mkdir(parents=True, exist_ok=True)
    entry = Publication(
        source=report.data_source_type,
        dataset_id=report.dataset_id,
        published=datetime.fromtimestamp(path.stat().st_mtime, UTC),
        result=summary,
    )
    with TemporaryDirectory(dir=folder) as tmp:
        output = Path(tmp) / f"{path.stat().st_mtime_ns}.json"
        output.write_text(entry.model_dump_json(), encoding="utf-8")
        output.replace(folder / output.name)


def prior_runs(path: Path, report, published):
    history = []
    folder = path.parent / "history" / report.data_source_type
    for file in sorted(folder.glob("*.json"), reverse=True)[:10]:
        entry = Publication.model_validate_json(file.read_bytes())
        if entry.source != report.data_source_type:
            raise ValueError("Inconsistent history source")
        if entry.published < published and entry.dataset_id == report.dataset_id:
            history.append(f"{entry.published:%Y-%m-%d %H:%M} UTC · {entry.result}")
    return history

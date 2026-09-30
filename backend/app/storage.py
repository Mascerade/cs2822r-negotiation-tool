"""JSON-file persistence: one file per run under DATA_DIR/runs/."""

from __future__ import annotations

import logging
import os
import re
import tempfile
from pathlib import Path

from .schemas import Run, RunListItem

logger = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[a-f0-9]{6,64}$")


class RunStore:
    def __init__(self, root: Path) -> None:
        self.dir = root / "runs"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, run_id: str) -> Path:
        if not _ID_RE.match(run_id):
            raise ValueError(f"Invalid run id {run_id!r}")
        return self.dir / f"{run_id}.json"

    def save(self, run: Run) -> None:
        path = self._path(run.id)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=f".{run.id}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(run.model_dump_json(indent=2))
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def load(self, run_id: str) -> Run | None:
        try:
            path = self._path(run_id)
        except ValueError:
            return None
        if not path.exists():
            return None
        return Run.model_validate_json(path.read_text(encoding="utf-8"))

    def delete(self, run_id: str) -> bool:
        path = self._path(run_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def list(self) -> list[RunListItem]:
        items: list[RunListItem] = []
        for path in self.dir.glob("*.json"):
            try:
                run = Run.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                logger.warning("skipping unreadable run file %s", path.name)
                continue
            items.append(summarize_run(run))
        items.sort(key=lambda i: i.created_at, reverse=True)
        return items


def summarize_run(run: Run) -> RunListItem:
    return RunListItem(
        id=run.id,
        created_at=run.created_at,
        role_names={k: v.name for k, v in run.setup.roles.items()},
        role_of_interest=run.setup.role_of_interest,
        status=run.status,
        end_reason=run.end_reason,
        rounds=run.current_round,
        max_rounds=run.setup.max_rounds,
        total_usd=run.cost_summary.total_usd,
    )

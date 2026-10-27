"""JSON-file persistence for cases: one file per case under DATA_DIR/cases/.

Simulations are ordinary runs and live in the RunStore; each carries its case_id.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from pathlib import Path

from .case_schemas import Case, CaseListItem

logger = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[a-f0-9]{6,64}$")


class CaseStore:
    def __init__(self, root: Path) -> None:
        self.dir = root / "cases"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, case_id: str) -> Path:
        if not _ID_RE.match(case_id):
            raise ValueError(f"Invalid case id {case_id!r}")
        return self.dir / f"{case_id}.json"

    def save(self, case: Case) -> None:
        path = self._path(case.id)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=f".{case.id}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(case.model_dump_json(indent=2))
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def load(self, case_id: str) -> Case | None:
        try:
            path = self._path(case_id)
        except ValueError:
            return None
        if not path.exists():
            return None
        return Case.model_validate_json(path.read_text(encoding="utf-8"))

    def delete(self, case_id: str) -> bool:
        path = self._path(case_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def list(self) -> list[CaseListItem]:
        items: list[CaseListItem] = []
        for path in self.dir.glob("*.json"):
            try:
                case = Case.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                logger.warning("skipping unreadable case file %s", path.name)
                continue
            items.append(summarize_case(case))
        items.sort(key=lambda i: i.created_at, reverse=True)
        return items


def summarize_case(case: Case) -> CaseListItem:
    model = case.model
    return CaseListItem(
        id=case.id,
        created_at=case.created_at,
        title=model.title if model else "Reading your materials",
        status=case.status,
        stage=case.stage,
        user_name=model.party(case.user_side).name if model else None,
        counterpart_name=model.party(case.counterpart_side).name if model else None,
        documents=len(case.documents),
        total_usd=case.total_usd,
    )

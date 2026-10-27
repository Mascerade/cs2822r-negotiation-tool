"""Export a real case as the frontend demo fixture (see docs/MOCK_DEMO.md).

    backend/.venv/bin/python backend/scripts/export_mock.py <case_id>

Reads backend/data (or NEGOTIAITOR_DATA_DIR) and writes frontend/public/mock/fixture.json:
the case plus every simulation transcript it references. The fixture holds case material,
so it is git-ignored; never commit it.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("NEGOTIAITOR_DATA_DIR", REPO / "backend" / "data"))
OUT = REPO / "frontend" / "public" / "mock" / "fixture.json"


def main(case_id: str) -> None:
    case_path = DATA / "cases" / f"{case_id}.json"
    if not case_path.exists():
        sys.exit(f"No case {case_id} in {DATA / 'cases'}")
    case = json.loads(case_path.read_text())
    if case.get("status") != "explored":
        sys.exit("Explore the case fully first; the demo replays a finished run.")

    runs = {}
    for exp in case["experiments"]:
        run_path = DATA / "runs" / f"{exp['run_id']}.json"
        if exp.get("run_id") and run_path.exists():
            runs[exp["run_id"]] = json.loads(run_path.read_text())

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"case": case, "runs": runs}))
    tests = sum(1 for t in case["strategy_tests"] if t.get("prediction"))
    print(f"Wrote {OUT.relative_to(REPO)}: {len(case['documents'])} documents, {len(runs)} transcripts, {tests} recorded move(s)")
    if not tests:
        print("Note: no strategy test with a prediction, so 'Try a move' will show an error in the demo.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])

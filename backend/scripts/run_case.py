"""Rerun a case's documents end to end with whatever models the environment selects.

    NEGOTIAITOR_PROVIDER=anthropic NEGOTIAITOR_DATA_DIR=/some/empty/dir \\
    NEGOTIAITOR_NEGOTIATOR_MODEL=claude-haiku-5-5 NEGOTIAITOR_NEGOTIATOR_EFFORT=low \\
    backend/.venv/bin/python backend/scripts/run_case.py path/to/source-case.json [--sims 8] [--rounds 6]

Used to compare models on the same materials. It copies the source case's documents into a new
case, keeps the user on the same party, explores, waits for the quiz and the map, and prints a
JSON summary. The new case and its transcripts land in NEGOTIAITOR_DATA_DIR. This calls the real
API and costs money.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402
from app.case_engine import CaseController, CaseRegistry  # noqa: E402
from app.case_schemas import Case, CaseDocument, ExploreSettings  # noqa: E402
from app.case_store import CaseStore  # noqa: E402
from app.engine import RunRegistry  # noqa: E402
from app.llm import default_llm  # noqa: E402
from app.storage import RunStore  # noqa: E402

TIMEOUT_S = 60 * 60


async def wait_until(controller: CaseController, done, what: str) -> None:
    start = time.monotonic()
    while not done(controller.case):
        if controller.case.status == "error":
            raise RuntimeError(f"{what} failed: {controller.case.error}")
        if time.monotonic() - start > TIMEOUT_S:
            raise TimeoutError(f"{what} took over {TIMEOUT_S // 60} minutes")
        await asyncio.sleep(2)


def summarize(case: Case, timings: dict[str, float]) -> dict:
    insights = case.synthesis.insights if case.synthesis else []
    citations = [c for i in insights for c in i.citations]
    outcomes = [e.outcome for e in case.experiments if e.outcome]
    return {
        "case_id": case.id,
        "negotiator_model": config.NEGOTIATOR_MODEL,
        "negotiator_effort": None if config.NEGOTIATOR_BUDGET_THINKING else config.NEGOTIATOR_EFFORT,
        "observer_model": config.OBSERVER_MODEL,
        "case_effort": [config.CASE_EFFORT_HIGH, config.CASE_EFFORT_MEDIUM],
        "seconds": {k: round(v) for k, v in timings.items()},
        "usd": {
            "total": round(case.total_usd, 3),
            "simulations": round(case.sim_costs_usd, 3),
            "case_calls": {phase: round(sum(c.usd for c in case.costs if c.phase == phase), 3) for phase in {c.phase for c in case.costs}},
        },
        "user_party": next((p.name for p in case.model.parties if p.key == case.user_side), None) if case.model else None,
        "profiles": [p.label for p in case.profiles],
        "strategies": [s.name for s in case.strategies],
        "experiments": dict(Counter(e.status for e in case.experiments)),
        "end_reasons": dict(Counter(o.end_reason for o in outcomes)),
        "mean_rounds": round(sum(o.rounds for o in outcomes) / len(outcomes), 2) if outcomes else None,
        "lessons": [
            {"kind": i.kind, "statement": i.statement, "score": i.confidence.score, "band": i.confidence.band}
            for i in insights
        ],
        "citations_verified": f"{sum(1 for c in citations if c.verified)}/{len(citations)}",
        "quiz_questions": len(case.quiz.questions) if case.quiz else 0,
        "map_nodes": len(case.graph.nodes) if case.graph else 0,
        "headline": case.synthesis.headline if case.synthesis else None,
    }


async def main(source: Path, sims: int, rounds: int) -> None:
    src = Case.model_validate_json(source.read_text())
    docs = [
        CaseDocument(id=d.id, filename=d.filename, text=d.text, word_count=d.word_count, est_tokens=d.est_tokens)
        for d in src.documents
    ]
    runs = RunRegistry(default_llm, RunStore(config.DATA_DIR))
    cases = CaseRegistry(default_llm, CaseStore(config.DATA_DIR), runs)
    timings: dict[str, float] = {}

    t = time.monotonic()
    controller = cases.create(docs, [])
    await wait_until(controller, lambda c: c.status == "ready", "Analysis")
    timings["analysis"] = time.monotonic() - t

    # Keep the user on the same party as the source case, matched by name.
    if src.model and controller.case.model:
        wanted = next((p.name for p in src.model.parties if p.key == src.user_side), None)
        for party in controller.case.model.parties:
            if party.name == wanted and party.key != controller.case.user_side:
                await controller.set_side(party.key)

    t = time.monotonic()
    controller.explore(ExploreSettings(n_sims=sims, max_rounds=rounds))
    await wait_until(controller, lambda c: c.status == "explored", "Exploration")
    timings["explore"] = time.monotonic() - t

    t = time.monotonic()
    await wait_until(
        controller, lambda c: c.quiz_status not in ("pending", "working") and c.graph_status not in ("pending", "working"), "Quiz and map"
    )
    timings["quiz_and_map"] = time.monotonic() - t

    print(json.dumps(summarize(controller.case, timings), indent=2))
    await cases.shutdown()
    await runs.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rerun a case's documents end to end with the configured models.")
    parser.add_argument("source", type=Path, help="A case JSON whose documents to reuse")
    parser.add_argument("--sims", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=6)
    args = parser.parse_args()
    asyncio.run(main(args.source, args.sims, args.rounds))

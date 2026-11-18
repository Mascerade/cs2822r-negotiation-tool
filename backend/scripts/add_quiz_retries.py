"""Give an existing case's quiz second-try questions (quizzes written before retries existed).

    backend/.venv/bin/python backend/scripts/add_quiz_retries.py <case_id>

One observer call (a few cents). Reads and writes the case in backend/data (or NEGOTIAITOR_DATA_DIR).
Without retries the app still works: a second try asks the original question again.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import case_prompts as cp  # noqa: E402
from app import config  # noqa: E402
from app.case_builders import apply_quiz_retries  # noqa: E402
from app.case_schemas import QuizRetriesOut  # noqa: E402
from app.case_store import CaseStore  # noqa: E402
from app.costs import cost_entry  # noqa: E402
from app.llm import default_llm  # noqa: E402


async def main(case_id: str) -> None:
    store = CaseStore(config.DATA_DIR)
    case = store.load(case_id)
    if case is None or case.quiz is None:
        sys.exit(f"No case {case_id} with a quiz in {store.dir}")
    out, usage = await default_llm().structured(
        cp.QUIZ_RETRY_SYSTEM, cp.quiz_retry_user_message(case.quiz), QuizRetriesOut, max_tokens=config.CASE_MAX_TOKENS, effort=config.CASE_EFFORT_MEDIUM
    )
    added = apply_quiz_retries(case.quiz, out)
    entry = cost_entry(usage, phase="quiz", agent="observer", requested_model=config.OBSERVER_MODEL)
    case.costs.append(entry)
    store.save(case)
    print(f"Added {added} of {len(case.quiz.questions)} retries to case {case_id} (${entry.usd:.3f})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1]))

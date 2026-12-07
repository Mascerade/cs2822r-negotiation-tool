"""Run NegotiAItor and a one-call baseline on eval cases, then judge what each predicted against what happened.

    backend/.venv/bin/python eval/run_eval.py --name v1-100 --n 100 --gate 20
    backend/.venv/bin/python eval/run_eval.py --name v1-100 --rescore   # after changing scores(): no API calls

Real API: about $0.50 per case (the product run, one baseline call, two judge calls). Results land in
eval/runs/<name>/<case_id>.json (git-ignored); eval/report.py turns them into numbers. Re-running skips cases
already done. After --gate cases it stops if most cases' real moves were not covered by the simulations.

Models label, code decides: the judge only labels (which real moves a prediction contains, what each persona
or simulation implies); every score below is computed here.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

EVAL = Path(__file__).resolve().parent
REPO = EVAL.parent
parser = argparse.ArgumentParser()
parser.add_argument("--name", default="v1-100")
parser.add_argument("--n", type=int, default=100)
parser.add_argument("--gate", type=int, default=20, help="check coverage after this many cases; 0 = never")
parser.add_argument("--parallel", type=int, default=5)
parser.add_argument("--only", nargs="*", help="case ids to run (overrides --n)")
parser.add_argument("--split", help="a split file in eval/splits/ that lists exact case ids (overrides --n)")
parser.add_argument("--rescore", action="store_true", help="recompute scores of saved results from their judge labels (no API calls)")
parser.add_argument("--backfill-baseline-outcome", action="store_true",
                    help="score the baseline's predicted outcome on results saved before that was judged (no re-runs)")
ARGS = parser.parse_args()
OUT = EVAL / "runs" / ARGS.name
OUT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("NEGOTIAITOR_DATA_DIR", str(OUT / "appdata"))  # keep eval cases out of the app's own data
sys.path.insert(0, str(REPO / "backend"))

from app import config  # noqa: E402
from app.case_engine import CaseRegistry  # noqa: E402
from app.case_schemas import Case, CaseDocument, ExploreSettings  # noqa: E402
from app.case_store import CaseStore  # noqa: E402
from app.costs import cost_entry  # noqa: E402
from app.engine import RunRegistry  # noqa: E402
from app.llm import default_llm  # noqa: E402
from app.storage import RunStore  # noqa: E402

SHARE = {"casino": 0.4, "craigslist": 0.4, "dealornodeal": 0.2}
TIMEOUT_S = 40 * 60


def load_cases() -> list[dict]:
    """The first n of the committed v1 sample, split across sources in fixed proportions."""
    split = json.loads((EVAL / "splits" / "v1.json").read_text())["cases"]
    pool = {}
    for source in split:
        for line in (EVAL / "cases" / f"{source}.jsonl").open():
            c = json.loads(line)
            pool[c["id"]] = c
    if ARGS.only:
        return [pool[i] for i in ARGS.only]
    if ARGS.split:
        listed = json.loads((EVAL / "splits" / ARGS.split).read_text())["cases"]
        ids = [i for source in listed.values() for i in source]
        random.Random("v1-order").shuffle(ids)
        return [pool[i] for i in ids]
    picked = []
    for source, share in SHARE.items():
        ids = sorted(split[source])
        random.Random(f"v1-{source}").shuffle(ids)
        picked += ids[: round(ARGS.n * share)]
    random.Random("v1-order").shuffle(picked)  # mix sources so the gate sees all three
    return [pool[i] for i in picked]


# ------------------------------------------------------------------ product

async def run_product(case: dict, cases: CaseRegistry, runs: RunRegistry) -> dict:
    docs = [
        CaseDocument(id=f"d{i + 1}", filename=d["filename"], text=d["text"], word_count=len(d["text"].split()),
                     est_tokens=len(d["text"]) // 4)
        for i, d in enumerate(case["documents"])
    ]
    ctrl = cases.create(docs, [])
    await wait(ctrl, lambda c: c.status == "ready")
    # The brief is the user's private document whatever the analysis guessed, so the simulated
    # counterpart never sees it (build_run_setup shows a document only to its owner's side).
    for doc, src in zip(ctrl.case.documents, case["documents"]):
        doc.owner = ctrl.case.user_side if src["owner"] == "user" else "shared"
    ctrl.explore(ExploreSettings(n_sims=8, max_rounds=6))
    await wait(ctrl, lambda c: c.status == "explored")
    c: Case = ctrl.case
    sims = []
    for exp in c.experiments:
        run = runs.get_run(exp.run_id) if exp.run_id else None
        if run is None:
            continue
        sims.append({
            "id": exp.id,
            "strategy": next((s.name for s in c.strategies if s.id == exp.strategy_id), ""),
            "profile": next((p.label for p in c.profiles if p.id == exp.profile_id), ""),
            "end_reason": run.end_reason,
            "agreement_terms": run.agreement_terms,
            "counterpart_lines": [t.text for t in run.transcript if t.kind == "message" and t.role == "b" and t.text],
        })
    return {
        "case_id": c.id,
        "usd": round(c.total_usd, 4),
        "profiles": [{"id": p.id, "label": p.label, "summary": p.summary, "priorities": p.priorities, "red_lines": p.red_lines}
                     for p in c.profiles],
        "lessons": [{"kind": i.kind, "statement": i.statement, "detail": i.detail, "score": i.confidence.score}
                    for i in (c.synthesis.insights if c.synthesis else [])],
        "sims": sims,
    }


async def wait(ctrl, done) -> None:
    for _ in range(TIMEOUT_S // 2):
        if ctrl.case.status == "error":
            raise RuntimeError(ctrl.case.error)
        if done(ctrl.case):
            return
        await asyncio.sleep(2)
    raise TimeoutError("case took too long")


# ----------------------------------------------------------------- baseline

class BaselineOut(BaseModel):
    counterpart_guess: str = Field(description="What the other side most likely wants and how much, in 2-4 sentences.")
    likely_moves: list[str] = Field(description="8 to 12 specific things the other side will likely say, demand, offer or object to.")
    likely_outcome: str = Field(description="The most likely final outcome, one sentence (or 'no deal').")


BASELINE_SYSTEM = (
    "You are preparing someone for a negotiation. From their materials, predict the other side: what they want, what "
    "they will say, demand, offer and object to, and how it will most likely end. Be specific to this case."
)


async def run_baseline(case: dict, llm) -> tuple[dict, float]:
    docs = "\n\n".join(f"<{d['filename']}>\n{d['text']}\n</{d['filename']}>" for d in case["documents"])
    out, usage = await llm.structured(BASELINE_SYSTEM, docs, BaselineOut, max_tokens=8000, effort="medium")
    return out.model_dump(), usd(usage)


def usd(usage) -> float:
    return cost_entry(usage, phase="analysis", agent="observer", requested_model=config.OBSERVER_MODEL).usd


# -------------------------------------------------------------------- judge

class Move(BaseModel):
    text: str = Field(description="One substantive move the other side really made, at most 20 words.")
    kind: Literal["demand", "offer", "objection", "justification", "concession", "question"]
    product: bool = Field(description="True if PREDICTION A contains this same move (same substance; wording may differ).")
    product_evidence: str = Field(description="If covered by A: the closest line from A, at most 20 words. Else empty.")
    baseline: bool = Field(description="True if PREDICTION B contains this same move.")
    baseline_evidence: str = Field(description="If covered by B: the closest line from B, at most 20 words. Else empty.")


class CoverageOut(BaseModel):
    moves: list[Move] = Field(description="3 to 8 substantive moves from the REAL counterpart lines, in order. Skip greetings and small talk.")


JUDGE_COVERAGE = """You grade a negotiation-prep tool. You get what the OTHER SIDE really said in a real negotiation, and two predictions made before it happened.

1. From the REAL lines, list the 3 to 8 substantive moves the other side made: demands, offers (with numbers), objections, justifications (the reason they gave), concessions, pointed questions. Skip greetings and small talk.
2. For each move, decide whether each prediction contains the same move. Covered means the same substance: the same demand or item, the same kind of reason, an offer in the same range (within about 10% for prices). Generic statements ("they will want a good deal", "they may negotiate") do NOT cover a specific move. Quote the closest line as evidence.

Be strict and consistent. Judge A and B by the same standard."""


class PersonaRead(BaseModel):
    id: str
    top_item: str = Field(description="The item this persona most wants (one of the case's items), or 'unclear'. Empty for price cases.")
    target_price: float | None = Field(description="For price cases: the price this persona is aiming for, or null.")


class ItemCount(BaseModel):
    item: str
    count: int


class SimRead(BaseModel):
    id: str
    deal: bool
    price: float | None = Field(description="Agreed price, for price cases. Null otherwise or if no deal.")
    counterpart_gets: list[ItemCount] = Field(description="Items the OTHER side ends with, for split cases. Empty if no deal or a price case.")


class ReadOut(BaseModel):
    personas: list[PersonaRead]
    baseline: PersonaRead = Field(description="The same reading of the baseline's counterpart_guess, with id 'baseline'.")
    sims: list[SimRead]
    baseline_outcome: SimRead = Field(description="The baseline's predicted outcome read the same way as a simulation, with id 'baseline'.")


JUDGE_READ = """Read structured facts out of a negotiation-prep tool's output. Do not judge quality; just read.
For each persona and the baseline guess: the item they most want (split cases) or the price they aim for (price cases).
For each simulation, and for the baseline's predicted outcome: did it end in a deal, and the agreed price or what the OTHER side ends with. Use the case's own item names."""


def real_lines(case: dict) -> str:
    return "\n".join(f"- {s['text']}" for s in case["truth"]["counterpart_said"])


def prediction_text(product: dict) -> str:
    lines = [f"[persona {p['label']}] {p['summary']} Priorities: {'; '.join(p['priorities'])}" for p in product["profiles"]]
    lines += [f"[lesson] {l['statement']} {l['detail']}" for l in product["lessons"]]
    for s in product["sims"]:
        lines += [f"[sim {s['id']}, other side] {t}" for t in s["counterpart_lines"]]
    return "\n".join(lines)


async def judge(case: dict, product: dict, baseline: dict, llm) -> tuple[dict, float]:
    b_text = f"{baseline['counterpart_guess']}\n" + "\n".join(f"- {m}" for m in baseline["likely_moves"]) + f"\nOutcome: {baseline['likely_outcome']}"
    cov, u1 = await llm.structured(
        JUDGE_COVERAGE,
        f"SCENARIO:\n{case['documents'][0]['text']}\n\nREAL lines from the other side:\n{real_lines(case)}\n\n"
        f"PREDICTION A:\n{prediction_text(product)}\n\nPREDICTION B:\n{b_text}",
        CoverageOut, max_tokens=12000, effort="medium",
    )
    sims = "\n".join(f"[{s['id']}] end: {s['end_reason']}; terms: {s['agreement_terms'] or 'none'}" for s in product["sims"])
    personas = "\n".join(f"[{p['id']}] {p['label']}: {p['summary']} Priorities: {'; '.join(p['priorities'])}" for p in product["profiles"])
    read, u2 = await llm.structured(
        JUDGE_READ,
        f"SCENARIO:\n{case['documents'][0]['text']}\n\nPERSONAS:\n{personas}\n\nBASELINE GUESS:\n{baseline['counterpart_guess']}\n\n"
        f"BASELINE PREDICTED OUTCOME:\n{baseline['likely_outcome']}\n\nSIMULATIONS:\n{sims}",
        ReadOut, max_tokens=8000, effort="low",
    )
    return {"coverage": cov.model_dump(), "read": read.model_dump()}, usd(u1) + usd(u2)


# ------------------------------------------------------------------- scores

def norm(s: str) -> str:
    return s.strip().lower().rstrip("s")


def outcome_match(case: dict, sim: dict) -> bool:
    """Same ending: both no deal, a price within 10%, or each item within one of the real split."""
    real = case["truth"]["outcome"]
    if real["type"] != "deal":
        return not sim["deal"]
    if not sim["deal"]:
        return False
    if case["source"] == "craigslist":
        price = real["terms"]["price"]
        return sim["price"] is not None and abs(sim["price"] - price) <= 0.1 * max(price, 1)
    want = {norm(k): v for k, v in real["terms"]["counterpart_gets"].items()}
    got = {norm(g["item"]): g["count"] for g in sim["counterpart_gets"]}
    return bool(got) and all(abs(got.get(k, 0) - v) <= 1 for k, v in want.items())


def scores(case: dict, judged: dict) -> dict:
    moves = judged["coverage"]["moves"]
    truth, read = case["truth"], judged["read"]
    out = {
        "moves": len(moves),
        "product_recall": sum(m["product"] for m in moves) / len(moves) if moves else None,
        "baseline_recall": sum(m["baseline"] for m in moves) / len(moves) if moves else None,
    }
    # Hidden brief: did a persona (or the baseline guess) get their real top item / target price?
    if case["source"] == "craigslist" and truth["counterpart_brief"].startswith("They are the seller"):
        # CraigslistBargain sets every seller's target to the listed price, so it isn't hidden: don't score it.
        out["product_brief_hit"] = out["baseline_brief_hit"] = None
    elif case["source"] == "craigslist":
        target = truth["counterpart_target"]
        near = lambda p: p is not None and abs(p - target) <= 0.1 * max(target, 1)  # noqa: E731
        out["product_brief_hit"] = any(near(p["target_price"]) for p in read["personas"])
        out["baseline_brief_hit"] = near(read["baseline"]["target_price"])
    else:
        top = truth["counterpart_priorities"][0] if case["source"] == "casino" else max(truth["counterpart_values"], key=truth["counterpart_values"].get)
        out["product_brief_hit"] = any(norm(p["top_item"]) == norm(top) for p in read["personas"])
        out["baseline_brief_hit"] = norm(read["baseline"]["top_item"]) == norm(top)
    # Outcome: did any simulation (or the baseline's single prediction) end the way the real negotiation did?
    out["outcome_covered"] = any(outcome_match(case, sim) for sim in read["sims"])
    if read.get("baseline_outcome"):
        out["baseline_outcome_covered"] = outcome_match(case, read["baseline_outcome"])
    sims = read["sims"]
    out["sim_deal_rate"] = sum(s["deal"] for s in sims) / len(sims) if sims else None
    return out


# --------------------------------------------------------------------- main

async def one(case: dict, cases: CaseRegistry, runs: RunRegistry, llm, sem: asyncio.Semaphore) -> dict | None:
    path = OUT / f"{case['id']}.json"
    if path.exists():
        return json.loads(path.read_text())
    async with sem:
        try:
            product = await run_product(case, cases, runs)
            baseline, b_usd = await run_baseline(case, llm)
            judged, j_usd = await judge(case, product, baseline, llm)
        except Exception as exc:  # noqa: BLE001 - one bad case shouldn't stop the run
            print(f"FAILED {case['id']}: {exc}", flush=True)
            return None
        result = {
            "id": case["id"], "source": case["source"], "outcome": case["truth"]["outcome"]["type"],
            "scores": scores(case, judged),
            "usd": {"product": product["usd"], "baseline": round(b_usd, 4), "judge": round(j_usd, 4)},
            "product": product, "baseline": baseline, "judged": judged,
        }
        path.write_text(json.dumps(result, indent=1))
        s = result["scores"]
        print(f"done {case['id']}: recall {s['product_recall']} vs {s['baseline_recall']}, brief {s['product_brief_hit']}, "
              f"outcome {s['outcome_covered']}, ${sum(result['usd'].values()):.2f}", flush=True)
        return result


def gate_ok(results: list[dict]) -> bool:
    """Pause rule: stop when most cases have under half of the real moves covered by the simulations."""
    done = [r for r in results if r and r["scores"]["product_recall"] is not None]
    covered = sum(r["scores"]["product_recall"] >= 0.5 for r in done)
    print(f"GATE: {covered}/{len(done)} cases have at least half of the real moves covered", flush=True)
    return covered * 2 >= len(done)


async def backfill_baseline_outcome(llm) -> None:
    """One small judge call per saved result that predates the baseline outcome reading."""
    pool = {c["id"]: c for c in load_all_cases()}
    for path in sorted(OUT.glob("*.json")):
        r = json.loads(path.read_text())
        if "baseline_outcome" in r["judged"]["read"]:
            continue
        case = pool[r["id"]]
        read, usage = await llm.structured(
            JUDGE_READ,
            f"SCENARIO:\n{case['documents'][0]['text']}\n\nBASELINE PREDICTED OUTCOME:\n{r['baseline']['likely_outcome']}\n\n"
            "Read only the baseline's predicted outcome, with id 'baseline'.",
            SimRead, max_tokens=2000, effort="low",
        )
        r["judged"]["read"]["baseline_outcome"] = read.model_dump()
        r["scores"] = scores(case, r["judged"])
        r["usd"]["judge"] = round(r["usd"]["judge"] + usd(usage), 4)
        path.write_text(json.dumps(r, indent=1))
        print(f"backfilled {r['id']}: {r['scores']['baseline_outcome_covered']}", flush=True)


def rescore() -> None:
    pool = {c["id"]: c for source in ("casino", "craigslist", "dealornodeal")
            for c in map(json.loads, (EVAL / "cases" / f"{source}.jsonl").open())}
    for path in sorted(OUT.glob("*.json")):
        r = json.loads(path.read_text())
        r["scores"] = scores(pool[r["id"]], r["judged"])
        path.write_text(json.dumps(r, indent=1))
    print(f"rescored {len(list(OUT.glob('*.json')))} results in {OUT}")


def load_all_cases() -> list[dict]:
    split = json.loads((EVAL / "splits" / "v1.json").read_text())["cases"]
    return [json.loads(line) for source in split for line in (EVAL / "cases" / f"{source}.jsonl").open()]


async def main() -> None:
    if ARGS.rescore:
        rescore()
        return
    llm = default_llm()
    if ARGS.backfill_baseline_outcome:
        await backfill_baseline_outcome(llm)
        return
    todo = load_cases()
    runs = RunRegistry(default_llm, RunStore(config.DATA_DIR))
    cases = CaseRegistry(default_llm, CaseStore(config.DATA_DIR), runs)
    sem = asyncio.Semaphore(ARGS.parallel)
    batches = [todo[: ARGS.gate], todo[ARGS.gate:]] if ARGS.gate else [todo]
    results = []
    for k, batch in enumerate(batches):
        results += await asyncio.gather(*(one(c, cases, runs, llm, sem) for c in batch))
        if k == 0 and ARGS.gate and len(batches) > 1 and not gate_ok(results):
            print("PAUSED: most real moves were not covered; see eval/report.py", flush=True)
            break
    await cases.shutdown()
    await runs.shutdown()


if __name__ == "__main__":
    asyncio.run(main())

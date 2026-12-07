"""Check the judge: re-label a sample of cases blind and measure agreement.

    python3 eval/audit.py packets v2-300 <dir>   # writes one blind packet per sampled case to <dir>
    python3 eval/audit.py score v2-300           # compares eval/audit/<name>.json with the judge's labels

A packet holds what the judge saw (the real lines, prediction A = NegotiAItor, prediction B = the baseline) and the
judge's list of real moves, without its covered / not-covered labels. A second grader labels each move blind and
saves eval/audit/<name>.json as {"<case id>": [{"real": bool, "product": bool, "baseline": bool}, ...]}, one entry
per move in packet order. "real" says whether the move really is in the real lines.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parent
SAMPLE = {"casino": 8, "craigslist": 8, "dealornodeal": 4}
SEED = "audit-v1"


def sample(name: str) -> list[dict]:
    rows = [json.loads(p.read_text()) for p in sorted((EVAL / "runs" / name).glob("*.json"))]
    rng = random.Random(SEED)
    picked = []
    for source, k in SAMPLE.items():
        picked += rng.sample([r for r in rows if r["source"] == source], k)
    return picked


def packets(name: str, out: Path) -> None:
    sys.path.insert(0, str(EVAL))
    out.mkdir(parents=True, exist_ok=True)
    cases = {c["id"]: c for s in SAMPLE for c in map(json.loads, (EVAL / "cases" / f"{s}.jsonl").open())}
    for r in sample(name):
        c, b = cases[r["id"]], r["baseline"]
        pred_a = prediction_text(r["product"])
        pred_b = f"{b['counterpart_guess']}\n" + "\n".join(f"- {m}" for m in b["likely_moves"]) + f"\nOutcome: {b['likely_outcome']}"
        moves = "\n".join(f"{i + 1}. [{m['kind']}] {m['text']}" for i, m in enumerate(r["judged"]["coverage"]["moves"]))
        real = "\n".join(f"- {s['text']}" for s in c["truth"]["counterpart_said"])
        (out / f"{r['id']}.txt").write_text(
            f"CASE {r['id']}\n\nSCENARIO:\n{c['documents'][0]['text']}\n\nREAL lines from the other side:\n{real}\n\n"
            f"MOVES TO LABEL:\n{moves}\n\nPREDICTION A:\n{pred_a}\n\nPREDICTION B:\n{pred_b}\n"
        )
    print(f"wrote {len(SAMPLE) and sum(SAMPLE.values())} packets to {out}")


def prediction_text(product: dict) -> str:
    """Same text the judge saw (run_eval.prediction_text), copied so this script needs no backend imports."""
    lines = [f"[persona {p['label']}] {p['summary']} Priorities: {'; '.join(p['priorities'])}" for p in product["profiles"]]
    lines += [f"[lesson] {l['statement']} {l['detail']}" for l in product["lessons"]]
    for s in product["sims"]:
        lines += [f"[sim {s['id']}, other side] {t}" for t in s["counterpart_lines"]]
    return "\n".join(lines)


def kappa(a: list[bool], b: list[bool]) -> float:
    """Cohen's kappa: agreement corrected for what two graders would agree on by chance."""
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    chance = pa * pb + (1 - pa) * (1 - pb)
    return (observed - chance) / (1 - chance) if chance < 1 else 1.0


def score(name: str) -> None:
    audit = json.loads((EVAL / "audit" / f"{name}.json").read_text())
    judged = {r["id"]: r["judged"]["coverage"]["moves"] for r in sample(name)}
    print(f"# Judge audit, {name}: {len(audit)} cases, {sum(map(len, audit.values()))} moves\n")
    print("| Label | Judge says yes | Auditor says yes | Agreement | Cohen's kappa |\n|---|---|---|---|---|")
    real = [m["real"] for labels in audit.values() for m in labels]
    print(f"| Move is really in the transcript | 100% | {100 * sum(real) / len(real):.0f}% | {100 * sum(real) / len(real):.0f}% | n/a |")
    for key, label in (("product", "Covered by NegotiAItor"), ("baseline", "Covered by the baseline")):
        a, b = [], []
        for cid, labels in audit.items():
            if len(labels) != len(judged[cid]):
                sys.exit(f"{cid}: {len(labels)} audit labels for {len(judged[cid])} moves")
            a += [m[key] for m in judged[cid]]
            b += [m[key] for m in labels]
        agree = sum(x == y for x, y in zip(a, b)) / len(a)
        print(f"| {label} | {100 * sum(a) / len(a):.0f}% | {100 * sum(b) / len(b):.0f}% | {100 * agree:.0f}% | {kappa(a, b):.2f} |")
    # Does the headline gap survive a different grader? Mean per-case recall gap under each grader's labels.
    def gap(labels: dict) -> float:
        per = [sum(m["product"] - m["baseline"] for m in ms) / len(ms) for ms in labels.values() if ms]
        return 100 * sum(per) / len(per)
    print(f"\nReal moves covered, NegotiAItor minus baseline on these cases: judge {gap(judged):+.0f} pts, auditor {gap(audit):+.0f} pts.")


if __name__ == "__main__":
    {"packets": lambda: packets(sys.argv[2], Path(sys.argv[3])), "score": lambda: score(sys.argv[2])}[sys.argv[1]]()

"""Summarize an eval run: python3 eval/report.py v1-100

Reads eval/runs/<name>/*.json (from run_eval.py) and prints the metrics as a markdown table, overall and per
source, with paired bootstrap 95% confidence intervals for NegotiAItor minus the one-call baseline.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs"
B = 5000


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def ci(xs: list[float], seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap 95% interval of the mean."""
    if not xs:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    means = sorted(mean([rng.choice(xs) for _ in xs]) for _ in range(B))
    return means[int(0.025 * B)], means[int(0.975 * B)]


def pct(x: float) -> str:
    return "n/a" if x != x else f"{100 * x:.0f}%"


def block(rows: list[dict]) -> list[str]:
    def col(key: str) -> list[float]:
        return [float(r["scores"][key]) for r in rows if r["scores"].get(key) is not None]

    pr, br = col("product_recall"), col("baseline_recall")
    diffs = [float(r["scores"]["product_recall"] - r["scores"]["baseline_recall"]) for r in rows
             if r["scores"]["product_recall"] is not None and r["scores"]["baseline_recall"] is not None]
    pb, bb = col("product_brief_hit"), col("baseline_brief_hit")
    brief_diffs = [p - b for p, b in zip(pb, bb)]
    lo, hi = ci(diffs)
    blo, bhi = ci(brief_diffs, 1)
    covered = [1.0 if x >= 0.5 else 0.0 for x in pr]
    return [
        f"| Real moves covered (recall) | {pct(mean(pr))} | {pct(mean(br))} | {100 * mean(diffs):+.0f} pts [{100 * lo:+.0f}, {100 * hi:+.0f}] |",
        f"| Cases with at least half the moves covered | {pct(mean(covered))} | {pct(mean([1.0 if x >= 0.5 else 0.0 for x in br]))} | |",
        f"| Real hidden priority or target found | {pct(mean(pb))} | {pct(mean(bb))} | {100 * mean(brief_diffs):+.0f} pts [{100 * blo:+.0f}, {100 * bhi:+.0f}] |",
        f"| Real outcome predicted (any simulation / the baseline's one guess) | {pct(mean(col('outcome_covered')))} | {pct(mean(col('baseline_outcome_covered')))} | |",
        f"| Simulations ending in a deal | {pct(mean(col('sim_deal_rate')))} | n/a | |",
    ]


def main(name: str) -> None:
    rows = [json.loads(p.read_text()) for p in sorted((RUNS / name).glob("*.json"))]
    if not rows:
        sys.exit(f"No results in {RUNS / name}")
    cost = sum(sum(r["usd"].values()) for r in rows)
    real_deal = mean([1.0 if r["outcome"] == "deal" else 0.0 for r in rows])
    print(f"# Eval {name}: {len(rows)} cases, ${cost:.2f} (${cost / len(rows):.2f} per case)\n")
    print(f"Real negotiations that ended in a deal: {pct(real_deal)}\n")
    header = ["| Metric | NegotiAItor | One-call baseline | Difference [95% CI] |", "|---|---|---|---|"]
    print("\n".join(header + block(rows)))
    for source in sorted({r["source"] for r in rows}):
        sub = [r for r in rows if r["source"] == source]
        print(f"\n## {source} ({len(sub)} cases)\n")
        print("\n".join(header + block(sub)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "v1-100")

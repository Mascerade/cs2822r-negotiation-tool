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
    """One row per metric: NegotiAItor, the baseline, and their paired difference with a 95% interval."""
    def pair(product, baseline) -> tuple[list[float], list[float]]:
        ps, bs = [], []
        for r in rows:
            p, b = product(r), baseline(r)
            if p is not None and b is not None:
                ps.append(float(p))
                bs.append(float(b))
        return ps, bs

    def row(label: str, ps: list[float], bs: list[float], seed: int) -> str:
        diffs = [p - b for p, b in zip(ps, bs)]
        lo, hi = ci(diffs, seed)
        return f"| {label} | {pct(mean(ps))} | {pct(mean(bs))} | {100 * mean(diffs):+.0f} pts [{100 * lo:+.0f}, {100 * hi:+.0f}] |"

    s = lambda key: lambda r: r["scores"].get(key)  # noqa: E731
    half = lambda key: lambda r: None if r["scores"].get(key) is None else r["scores"][key] >= 0.5  # noqa: E731
    base_deal = lambda r: (r["judged"]["read"].get("baseline_outcome") or {}).get("deal")  # noqa: E731
    real_deal = mean([1.0 if r["outcome"] == "deal" else 0.0 for r in rows])
    deal_p, deal_b = pair(s("sim_deal_rate"), base_deal)
    return [
        row("Real outcome predicted (any simulation / the baseline's one guess)", *pair(s("outcome_covered"), s("baseline_outcome_covered")), 0),
        row("Real moves covered (recall)", *pair(s("product_recall"), s("baseline_recall")), 1),
        row("Cases with at least half the moves covered", *pair(half("product_recall"), half("baseline_recall")), 2),
        row("Hidden priority or target found", *pair(s("product_brief_hit"), s("baseline_brief_hit")), 3),
        f"| Predicted a deal (real negotiations: {pct(real_deal)}) | {pct(mean(deal_p))} | {pct(mean(deal_b))} | closer to real is better |",
    ]


def main(name: str) -> None:
    rows = [json.loads(p.read_text()) for p in sorted((RUNS / name).glob("*.json"))]
    if not rows:
        sys.exit(f"No results in {RUNS / name}")
    cost = sum(sum(r["usd"].values()) for r in rows)
    print(f"# Eval {name}: {len(rows)} cases, ${cost:.2f} (${cost / len(rows):.2f} per case)\n")
    header = ["| Metric | NegotiAItor | One-call baseline | Difference [95% CI] |", "|---|---|---|---|"]
    print("\n".join(header + block(rows)))
    for source in sorted({r["source"] for r in rows}):
        sub = [r for r in rows if r["source"] == source]
        print(f"\n## {source} ({len(sub)} cases)\n")
        print("\n".join(header + block(sub)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "v1-100")

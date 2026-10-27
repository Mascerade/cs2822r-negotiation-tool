"""Confidence scores for insights and strategy predictions.

The model labels the evidence (which simulations support or contradict a claim, and how
the documents relate to it); this module does the arithmetic, so every score can be
explained and reproduced. VISION.md explains the reasoning behind each term.
"""

from __future__ import annotations

from .case_schemas import Confidence, DocRelation

SIM_CEILING = 0.8  # simulations alone never exceed 80: same-model runs share biases
DOC_SUPPORTED = 0.5
DOC_PREMISE = 0.25


def doc_evidence(relation: DocRelation, has_verified_citation: bool) -> float:
    if not has_verified_citation:
        return 0.0
    if relation == "supported":
        return DOC_SUPPORTED
    if relation == "premise":
        return DOC_PREMISE
    return 0.0


def band(score: int) -> str:
    if score >= 70:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def compute(
    *,
    k: int,
    n: int,
    profiles_covered: int,
    profiles_total: int,
    relation: DocRelation,
    has_verified_citation: bool,
    early_read: bool = False,
) -> Confidence:
    """k supporting simulations out of n where the claim was testable."""
    if relation == "contradicted":
        return Confidence(
            score=None,
            band="flagged",
            k=k,
            n=n,
            profiles_covered=profiles_covered,
            profiles_total=profiles_total,
            doc_evidence=0.0,
            early_read=early_read,
            explanation="Your materials contradict this, so treat it with suspicion.",
        )

    e_doc = doc_evidence(relation, has_verified_citation)
    if n == 0:
        e_sim = 0.0
    else:
        support = (k + 1) / (n + 2)
        diversity = profiles_covered / profiles_total if profiles_total else 0.0
        e_sim = SIM_CEILING * support * (0.5 + 0.5 * diversity)
    score = round(100 * (1 - (1 - e_sim) * (1 - e_doc)))

    parts = []
    if n:
        parts.append(
            f"Held in {k} of {n} simulations where it came up, across {profiles_covered} of "
            f"{profiles_total} guesses about the counterpart."
        )
    else:
        parts.append("No simulation tested this directly.")
    if e_doc == DOC_SUPPORTED:
        parts.append("Your materials back it directly.")
    elif e_doc == DOC_PREMISE:
        parts.append("Your materials back its premise.")
    if early_read:
        parts.append("Early read: more simulations may change this.")

    return Confidence(
        score=score,
        band=band(score),  # type: ignore[arg-type]
        k=k,
        n=n,
        profiles_covered=profiles_covered,
        profiles_total=profiles_total,
        doc_evidence=e_doc,
        early_read=early_read,
        explanation=" ".join(parts),
    )

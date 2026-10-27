from __future__ import annotations

import pytest

from app.confidence import compute


def _score(k, n, covered, relation="none", cited=False, total=4):
    return compute(
        k=k, n=n, profiles_covered=covered, profiles_total=total, relation=relation, has_verified_citation=cited
    )


@pytest.mark.parametrize(
    ("k", "n", "covered", "sims_only", "with_docs"),
    [
        (3, 8, 2, 24, 62),
        (2, 2, 2, 45, 73),
        (6, 8, 4, 56, 78),
        (8, 8, 4, 72, 86),
    ],
)
def test_worked_examples_from_vision(k, n, covered, sims_only, with_docs):
    assert _score(k, n, covered).score == sims_only
    assert _score(k, n, covered, relation="supported", cited=True).score == with_docs


def test_documents_only_scores_fifty():
    assert _score(0, 0, 0, relation="supported", cited=True).score == 50


def test_nothing_scores_zero():
    result = _score(0, 0, 0)
    assert result.score == 0
    assert result.band == "low"


def test_unverified_citation_earns_nothing():
    assert _score(0, 0, 0, relation="supported", cited=False).score == 0


def test_premise_counts_half():
    assert _score(0, 0, 0, relation="premise", cited=True).score == 25


def test_contradiction_is_flagged_not_scored():
    result = _score(8, 8, 4, relation="contradicted", cited=True)
    assert result.score is None
    assert result.band == "flagged"


def test_two_of_two_ranks_below_six_of_eight():
    assert _score(2, 2, 2).score < _score(6, 8, 4).score


def test_bands():
    assert _score(8, 8, 4).band == "high"
    assert _score(6, 8, 4).band == "medium"
    assert _score(3, 8, 2).band == "low"


def test_explanation_is_plain_words():
    text = _score(6, 8, 4, relation="supported", cited=True).explanation
    assert "6 of 8" in text and "Backed by your documents" in text

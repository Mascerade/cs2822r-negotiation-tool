from __future__ import annotations

from collections import Counter

import pytest

from app import prompts
from app.case_schemas import Case, CaseDocument, CaseModel, CounterpartProfile, Party, Strategy
from app.experiments import build_matrix, build_run_setup, estimate_explore_usd


@pytest.mark.parametrize(("n", "s", "p"), [(8, 4, 4), (8, 6, 3), (8, 5, 4), (6, 4, 3), (12, 6, 4), (4, 4, 2)])
def test_matrix_covers_every_profile_twice_and_every_strategy_once(n, s, p):
    strategies = [f"s{i}" for i in range(s)]
    profiles = [f"p{i}" for i in range(p)]
    pairs = build_matrix(strategies, profiles, n)
    assert len(pairs) == n
    assert len(set(pairs)) == n  # no duplicates while n <= s * p
    s_counts = Counter(pair[0] for pair in pairs)
    p_counts = Counter(pair[1] for pair in pairs)
    assert all(s_counts[x] >= 1 for x in strategies)
    assert all(p_counts[x] >= 2 for x in profiles)
    assert max(p_counts.values()) - min(p_counts.values()) <= 1


def test_matrix_is_deterministic():
    assert build_matrix(["a", "b", "c"], ["x", "y"], 5) == build_matrix(["a", "b", "c"], ["x", "y"], 5)


def test_matrix_wraps_past_all_pairs():
    pairs = build_matrix(["a"], ["x", "y"], 5)
    assert len(pairs) == 5


def _case() -> Case:
    return Case(
        id="abc123",
        user_side="p2",
        documents=[
            CaseDocument(id="d1", filename="brief.docx", text="MY SECRET BRIEF", word_count=3, est_tokens=4, owner="p2"),
            CaseDocument(id="d2", filename="news.docx", text="Public news", word_count=2, est_tokens=3, owner="shared"),
        ],
        model=CaseModel(
            title="t",
            summary="s",
            parties=[
                Party(key="p1", name="Mayor", description="Runs the town"),
                Party(key="p2", name="Officer", description="Border Authority", red_lines=["All registered"], batna="Escalate"),
            ],
        ),
    )


STRATEGY = Strategy(id="st1", name="Register in place", summary="Mobile registration", moves=["UNIQUE STRATEGY MOVE"])
PROFILE = CounterpartProfile(id="c1", label="Protector", summary="UNIQUE PROFILE SECRET", priorities=["Keep families"])


def test_adapter_puts_user_on_side_a_with_their_private_docs():
    setup = build_run_setup(_case(), STRATEGY, PROFILE, opening="counterpart", max_rounds=5)
    assert setup.roles["a"].name == "Officer"
    assert setup.roles["b"].name == "Mayor"
    assert setup.opening_role == "b"
    assert {d.id: d.visibility for d in setup.documents} == {"d1": "a", "d2": "shared"}


def test_counterpart_never_sees_user_private_material_or_strategy():
    setup = build_run_setup(_case(), STRATEGY, PROFILE, opening="user", max_rounds=5)
    counterpart_view = prompts.negotiator_system(setup, "b")
    assert "MY SECRET BRIEF" not in counterpart_view
    assert "UNIQUE STRATEGY MOVE" not in counterpart_view
    assert "Public news" in counterpart_view
    assert "UNIQUE PROFILE SECRET" in counterpart_view


def test_user_never_sees_counterpart_profile():
    setup = build_run_setup(_case(), STRATEGY, PROFILE, opening="user", max_rounds=5)
    user_view = prompts.negotiator_system(setup, "a")
    assert "UNIQUE PROFILE SECRET" not in user_view
    assert "MY SECRET BRIEF" in user_view
    assert "UNIQUE STRATEGY MOVE" in user_view


def test_estimate_grows_with_sims():
    case = _case()
    assert 0 < estimate_explore_usd(case, 4, 6) < estimate_explore_usd(case, 8, 6)


def test_counterpart_documents_are_known_to_both_sides():
    case = _case()
    case.documents.append(
        CaseDocument(id="d3", filename="their-list.docx", text="THEIR LIST", word_count=2, est_tokens=3, owner="p1")
    )
    setup = build_run_setup(case, STRATEGY, PROFILE, opening="user", max_rounds=5)
    assert {d.id: d.visibility for d in setup.documents}["d3"] == "shared"
    assert "THEIR LIST" in prompts.negotiator_system(setup, "a")

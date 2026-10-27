"""Turning a case into simulations: the experiment matrix, the run adapter and cost estimates."""

from __future__ import annotations

from . import config
from .case_prompts import profile_brief, strategy_brief
from .case_schemas import Case, CounterpartProfile, Experiment, Strategy
from .costs import price_for
from .schemas import RoleConfig, RunSetup, SetupDocument, Visibility

# ---------------------------------------------------------------------------
# Matrix
# ---------------------------------------------------------------------------


def build_matrix(strategy_ids: list[str], profile_ids: list[str], n: int) -> list[tuple[str, str]]:
    """Pick n (strategy, profile) pairs that spread evenly over both lists.

    Greedy: always take the unused pair whose strategy and profile have been used least,
    breaking ties by list order. Deterministic for the same input. With n <= S * P there are
    no duplicates; past that, pairs repeat in the same balanced order.
    """
    if not strategy_ids or not profile_ids:
        return []
    s_count = dict.fromkeys(strategy_ids, 0)
    p_count = dict.fromkeys(profile_ids, 0)
    used: set[tuple[str, str]] = set()
    pairs: list[tuple[str, str]] = []
    all_pairs = [(s, p) for s in strategy_ids for p in profile_ids]
    for _ in range(n):
        if len(used) == len(all_pairs):
            used.clear()
        s, p = min(
            (pair for pair in all_pairs if pair not in used),
            key=lambda pair: (
                s_count[pair[0]] + p_count[pair[1]],
                s_count[pair[0]],
                p_count[pair[1]],
                strategy_ids.index(pair[0]),
                profile_ids.index(pair[1]),
            ),
        )
        used.add((s, p))
        s_count[s] += 1
        p_count[p] += 1
        pairs.append((s, p))
    return pairs


def plan_experiments(case: Case, n: int, *, start_index: int = 1) -> list[Experiment]:
    pairs = build_matrix([s.id for s in case.strategies if s.source == "designer"], [p.id for p in case.profiles], n)
    return [
        Experiment(
            id=f"e{start_index + i}",
            strategy_id=s,
            profile_id=p,
            # Alternate who opens, so opening advantage doesn't masquerade as a strategy effect.
            opening="user" if i % 2 == 0 else "counterpart",
        )
        for i, (s, p) in enumerate(pairs)
    ]


def profiles_by_plausibility(case: Case) -> list[CounterpartProfile]:
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(case.profiles, key=lambda p: (order[p.plausibility], case.profiles.index(p)))


# ---------------------------------------------------------------------------
# Adapter: one experiment -> a v1 RunSetup
# ---------------------------------------------------------------------------


def _clip(text: str, limit: int = 120) -> str:
    text = text.strip() or "Unnamed"
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_run_setup(
    case: Case, strategy: Strategy, profile: CounterpartProfile, *, opening: str, max_rounds: int
) -> RunSetup:
    """Role a is always the user (their private docs + strategy); role b is the counterpart (profile)."""
    assert case.model is not None
    me = case.model.party(case.user_side)
    them = case.model.party(case.counterpart_side)

    documents = []
    for doc in case.documents:
        # Everything here was uploaded by the user, so the user knows it. Only the user's own
        # private material is hidden from the counterpart; a document that belongs to the
        # counterpart (theirs, but in the user's hands) is known to both.
        visibility: Visibility = "a" if doc.owner == case.user_side else "shared"
        documents.append(SetupDocument(id=doc.id, filename=doc.filename, text=doc.text, visibility=visibility))

    my_lines = list(me.red_lines) + ([f"Walk-away alternative: {me.batna}"] if me.batna else [])
    their_lines = list(profile.red_lines) + ([f"Walk-away alternative: {profile.batna}"] if profile.batna else [])
    return RunSetup(
        roles={
            "a": RoleConfig(
                name=_clip(me.name),
                description=me.description,
                goals="; ".join(me.interests),
                red_lines="; ".join(my_lines),
                style=strategy.name,
            ),
            "b": RoleConfig(
                name=_clip(them.name),
                description=them.description,
                goals="; ".join(profile.priorities),
                red_lines="; ".join(their_lines),
                style=profile.style,
            ),
        },
        role_of_interest="a",
        opening_role="a" if opening == "user" else "b",
        max_rounds=max_rounds,
        documents=documents,
        private_context={"a": strategy_brief(strategy), "b": profile_brief(profile)},
    )


# ---------------------------------------------------------------------------
# Cost estimates (shown before spending; deliberately a little pessimistic)
# ---------------------------------------------------------------------------

_SYSTEM_OVERHEAD = 1_500
_TURN_OUTPUT = 900  # spoken text plus thinking
_MESSAGE_TOKENS = 350


def _usd(model: str, *, input_: int = 0, cache_write: int = 0, cache_read: int = 0, output: int = 0) -> float:
    price = price_for(model)
    return (input_ * price.input + cache_write * price.cache_write + cache_read * price.cache_read + output * price.output) / 1e6


def _doc_tokens(case: Case) -> int:
    return sum(d.est_tokens for d in case.documents)


def estimate_sim_usd(case: Case, max_rounds: int) -> float:
    context = _doc_tokens(case) + _SYSTEM_OVERHEAD
    total = 0.0
    for _agent in range(2):
        total += _usd(config.NEGOTIATOR_MODEL, cache_write=context)
        for turn in range(max_rounds):
            history = turn * 2 * _MESSAGE_TOKENS
            total += _usd(config.NEGOTIATOR_MODEL, cache_read=context, input_=history, output=_TURN_OUTPUT)
        # Debrief.
        total += _usd(config.NEGOTIATOR_MODEL, cache_read=context, input_=max_rounds * 2 * _MESSAGE_TOKENS, output=800)
    return total


def estimate_explore_usd(case: Case, n_sims: int, max_rounds: int) -> float:
    docs = _doc_tokens(case)
    transcripts = n_sims * max_rounds * 2 * _MESSAGE_TOKENS
    sonnet = config.OBSERVER_MODEL
    calls = (
        _usd(sonnet, input_=6_000, output=4_000)  # design
        + _usd(sonnet, input_=docs + transcripts + 6_000, output=8_000)  # synthesis
        + _usd(sonnet, input_=docs + 6_000, output=5_000)  # quiz
        + _usd(sonnet, input_=6_000, output=2_500)  # graph
    )
    return n_sims * estimate_sim_usd(case, max_rounds) + calls


def estimate_strategy_usd(case: Case, max_rounds: int) -> float:
    docs = _doc_tokens(case)
    sonnet = config.OBSERVER_MODEL
    transcripts = config.STRATEGY_MAX_SIMS * max_rounds * 2 * _MESSAGE_TOKENS
    return (
        config.STRATEGY_MAX_SIMS * estimate_sim_usd(case, max_rounds)
        + _usd(sonnet, input_=4_000, output=1_500)
        + _usd(sonnet, input_=docs + transcripts + 4_000, output=3_500)
    )

"""Offline stand-in for the Claude API, enabled with NEGOTIAITOR_DEMO=1.

Streams canned negotiation turns so the UI can be exercised without an API key
or any spend. Reported token usage is synthetic.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from .demo_case import BUILDERS
from .llm import T, TextCallback, TurnResult
from .schemas import (
    CallUsage,
    InferredAssumption,
    InfoNeed,
    Insight,
    NegotiationAction,
    NegotiatorDebrief,
    ObserverAnalysis,
    RedLineNote,
)

_ROUNDS_RE = re.compile(r"at most (\d+) rounds")

_LINES = [
    "Thank you for making time. I think we both want this resolved quickly and without anyone getting hurt. "
    "Before we talk about logistics, tell me what matters most to you here.",
    "What matters is that whatever we agree actually works on the ground, for the people who live here. "
    "Plans written far away have a way of falling apart in practice.",
    "That's fair. I have firm requirements, but there is more than one way to meet them. "
    "If I could meet mine without the measures you're worried about, would you work with me on the details?",
    "Possibly. But I need to know who carries the cost, and I need guarantees that families stay together.",
    "Then let's put something concrete on the table: we do the work where people already are, "
    "partners help with the cost, and we check in every week.",
    "That is closer to something I could defend to my community. Put it in writing with dates and I'll consider it.",
    "Here are the terms, written out so there is no confusion.",
    "I've read them. I can live with these.",
]

# Outcome patterns keyed by a stable hash of the run, so a batch of demo simulations varies.
_PATTERNS = ("deal_early", "deal_late", "walk_away", "no_deal")


def _usage(model: str, system: str, messages: Any, first: bool, output_words: int) -> CallUsage:
    prompt_tokens = len(system) // 4
    history_tokens = len(str(messages)) // 4
    return CallUsage(
        model=model,
        input_tokens=history_tokens,
        cache_write_tokens=prompt_tokens if first else 0,
        cache_read_tokens=0 if first else prompt_tokens,
        output_tokens=int(output_words * 1.4),
    )


class DemoLLM:
    def __init__(self, delay: float = 0.03) -> None:
        self.delay = delay
        self._calls = 0
        self._pattern: str | None = None

    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult:
        # Each run gets its own DemoLLM, and the two sides alternate, so the call count is the turn number.
        turn = self._calls
        self._calls += 1
        rounds_match = _ROUNDS_RE.search(system)
        last_turn = 2 * int(rounds_match.group(1)) - 1 if rounds_match else 11
        if self._pattern is None:
            self._pattern = _PATTERNS[sum(map(ord, system[-400:])) % len(_PATTERNS)]

        text = _LINES[min(turn, len(_LINES) - 1)] if turn < len(_LINES) else "Let me think about how to move us forward."
        for word in re.findall(r"\S+\s*", text):
            await on_text(word)
            await asyncio.sleep(self.delay)

        propose_at = {"deal_early": 4, "deal_late": max(4, last_turn - 1)}.get(self._pattern)
        action = None
        if propose_at is not None and turn == propose_at:
            action = NegotiationAction(
                type="propose_final_deal",
                deal_terms="1. Registration happens where people already are.\n2. Partners share the cost.\n"
                "3. Weekly check-ins for the first month.",
            )
        elif propose_at is not None and turn == propose_at + 1:
            action = NegotiationAction(type="accept_deal")
        elif self._pattern == "walk_away" and turn == 5:
            action = NegotiationAction(type="walk_away")
        return TurnResult(text=text, action=action, usage=_usage("claude-haiku-4-5", system, messages, turn < 2, len(text.split())))

    async def structured(
        self, system: str, user_message: str, output_format: type[T], *, max_tokens: int, effort: str
    ) -> tuple[T, CallUsage]:
        await asyncio.sleep(self.delay * 30)
        result = BUILDERS[output_format](system, user_message)
        usage = CallUsage(model="claude-sonnet-5-5", input_tokens=len(system + user_message) // 4, output_tokens=3_000)
        return result, usage

    async def debrief(self, system: str, messages: list[dict[str, Any]]) -> tuple[NegotiatorDebrief, CallUsage]:
        await asyncio.sleep(0.6)
        debrief = NegotiatorDebrief(
            red_lines=[
                RedLineNote(
                    red_line="No payment in food rations",
                    source="inferred_from_documents",
                    held=True,
                    notes="Donor policy in the documents prohibits in-kind payment.",
                )
            ],
            priorities_and_reasoning="(Demo) Secure access fast while protecting neutrality.",
            concessions_considered_but_withheld=["(Demo) A shorter nutritional assessment."],
            what_moved_me="(Demo) The offer of price-indexed cash.",
            read_on_counterpart="(Demo) Their real concern is their guards' families, not security as such.",
            information_i_lacked=["(Demo) Current market food prices near the camp."],
        )
        return debrief, _usage("claude-haiku-4-5", system, messages, False, 250)

    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]:
        await asyncio.sleep(1.5)
        analysis = ObserverAnalysis(
            outcome_summary="(Demo output) The sides reached a deal built around jointly vetted local staff and a "
            "price-indexed cash top-up, after the opening positions on guards and rations moved.",
            key_takeaways=[
                "Lead with the counterpart's underlying interest (guards' families' food security).",
                "Bring a price-indexed cash offer ready to table.",
                "Get a start date into any written terms.",
            ],
            general_assessment="(Demo) This is placeholder analysis from demo mode. Run with a real API key "
            "for a genuine assessment.",
            missed_opportunities=[
                Insight(
                    point="The nutritional assessment was never raised.",
                    evidence="T1 to T5 focus only on staffing and payment.",
                    recommendation="Package the one-week assessment with the first distribution.",
                )
            ],
            argument_gaps=[
                Insight(
                    point="There was no answer to 'cash buys nothing in the market'.",
                    evidence="T4",
                    recommendation="Bring data on local prices and a concrete indexing formula.",
                )
            ],
            info_to_obtain_beforehand=[
                InfoNeed(
                    item="Local food price index",
                    why_it_matters="It underpins the cash-versus-rations argument.",
                    how_to_obtain="Ask MASHA or local market monitors.",
                )
            ],
            inferred_assumptions=[
                InferredAssumption(
                    role="Camp Commander",
                    assumption="Would accept cash if it is indexed to prices",
                    basis="Improvised; not in its documents",
                    implication="The real counterpart may hold out for rations.",
                )
            ],
            simulation_caveats=["This is demo mode: all content is canned."],
            coach_note_effects="",
        )
        return analysis, CallUsage(
            model="claude-sonnet-5-5", input_tokens=len(user_message) // 4, output_tokens=3_000
        )

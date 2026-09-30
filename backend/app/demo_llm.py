"""Offline stand-in for the Claude API, enabled with NEGOTIAITOR_DEMO=1.

Streams canned negotiation turns so the UI can be exercised without an API key
or any spend. Reported token usage is synthetic.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from .llm import TextCallback, TurnResult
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

_LINES = [
    "Thank you for meeting with us. We share the same goal: getting food to the families in this camp as quickly "
    "and safely as possible. I'd like to understand what you need from us to make that happen.",
    "We need security. My guards know this camp, and nobody moves food here without them. That is not negotiable.",
    "I hear that security matters to you, and it matters to us too. Could we talk about what role guards would play, "
    "and who selects the distribution staff?",
    "My guards have families who are hungry too. If they work, they should be paid in rations, not cash that buys "
    "nothing in the market.",
    "Our donors don't allow in-kind payment, but we could fund a cash top-up indexed to local food prices, and hire "
    "community members you and we both vet.",
    "Indexed to prices, you say? Put it in writing, with a start date this week, and I will consider it.",
]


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

    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult:
        # Demo runs are sequential, so a call counter tracks the turn (it doesn't reset between runs).
        turn_index = self._calls % len(_LINES)
        self._calls += 1
        n = 0 if turn_index < 2 else 1
        text = _LINES[turn_index]
        for word in re.findall(r"\S+\s*", text):
            await on_text(word)
            await asyncio.sleep(self.delay)

        action = None
        if turn_index == len(_LINES) - 2:
            action = NegotiationAction(
                type="propose_final_deal",
                deal_terms="1. Community distribution staff vetted jointly.\n2. Cash top-up indexed to food prices.\n"
                "3. Guards stay at the perimeter only.",
            )
        elif turn_index == len(_LINES) - 1:
            action = NegotiationAction(type="accept_deal")
        return TurnResult(
            text=text, action=action, usage=_usage("claude-haiku-4-5", system, messages, n == 0, len(text.split()))
        )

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

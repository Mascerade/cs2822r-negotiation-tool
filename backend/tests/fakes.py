"""A scripted stand-in for the Claude API so tests never hit the network."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.demo_case import BUILDERS
from app.llm import TextCallback, TurnResult
from app.schemas import CallUsage, NegotiationAction, NegotiatorDebrief, ObserverAnalysis, RedLineNote


@dataclass
class ScriptedTurn:
    text: str
    action: str | None = None
    terms: str = ""
    # When set, the turn blocks until the event is set (lets tests pause/stop mid-turn).
    gate: asyncio.Event | None = None


def turn_usage(first: bool) -> CallUsage:
    # First call writes the system-prompt cache; later calls read it.
    return CallUsage(
        model="claude-haiku-4-5",
        input_tokens=200,
        cache_write_tokens=10_000 if first else 150,
        cache_read_tokens=0 if first else 10_000,
        output_tokens=100,
    )


def sample_debrief() -> NegotiatorDebrief:
    return NegotiatorDebrief(
        red_lines=[RedLineNote(red_line="No in-kind payment", source="inferred_from_documents", held=True, notes="n")],
        priorities_and_reasoning="p",
        concessions_considered_but_withheld=["c"],
        what_moved_me="m",
        read_on_counterpart="r",
        information_i_lacked=["i"],
    )


def sample_analysis() -> ObserverAnalysis:
    return ObserverAnalysis(
        outcome_summary="o",
        key_takeaways=["k"],
        general_assessment="g",
        missed_opportunities=[],
        argument_gaps=[],
        info_to_obtain_beforehand=[],
        inferred_assumptions=[],
        simulation_caveats=["s"],
        coach_note_effects="",
    )


@dataclass
class FakeLLM:
    script: list[ScriptedTurn]
    calls: list[dict[str, Any]] = field(default_factory=list)
    debrief_calls: list[dict[str, Any]] = field(default_factory=list)
    observer_calls: list[dict[str, Any]] = field(default_factory=list)
    structured_calls: list[dict[str, Any]] = field(default_factory=list)
    # Per output type: replaces the shared demo builder (e.g. to raise, or to return an edge case).
    overrides: dict[type, Any] = field(default_factory=dict)

    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult:
        index = len(self.calls)
        self.calls.append({"system": system, "messages": messages})
        turn = self.script[index] if index < len(self.script) else ScriptedTurn(text=f"filler {index}")
        for word in turn.text.split(" "):
            await on_text(word + " ")
            await asyncio.sleep(0)
        if turn.gate is not None:
            await turn.gate.wait()
        action = NegotiationAction(type=turn.action, deal_terms=turn.terms) if turn.action else None  # type: ignore[arg-type]
        return TurnResult(text=turn.text, action=action, usage=turn_usage(first=index < 2))

    async def debrief(self, system: str, messages: list[dict[str, Any]]) -> tuple[NegotiatorDebrief, CallUsage]:
        self.debrief_calls.append({"system": system, "messages": messages})
        return sample_debrief(), CallUsage(model="claude-haiku-4-5", input_tokens=300, cache_read_tokens=10_000, output_tokens=400)

    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]:
        self.observer_calls.append({"system": system, "user": user_message})
        return sample_analysis(), CallUsage(model="claude-sonnet-5-5", input_tokens=30_000, output_tokens=5_000)

    async def structured(self, system: str, user_message: str, output_format, *, max_tokens: int, effort: str):
        self.structured_calls.append({"system": system, "user": user_message, "type": output_format})
        await asyncio.sleep(0)
        builder = self.overrides.get(output_format, BUILDERS[output_format])
        return builder(system, user_message), CallUsage(model="claude-sonnet-5-5", input_tokens=5_000, output_tokens=2_000)

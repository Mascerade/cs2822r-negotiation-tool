"""The engine's only dependency on the Claude API.

`LLM` is a small protocol so tests can swap in a scripted fake without touching
the network (or the API key).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

import functools

from anthropic import AsyncAnthropic, AuthenticationError

from . import config
from .prompts import ACTION_TOOL_NAME, NEGOTIATION_ACTION_TOOL
from .schemas import CallUsage, NegotiationAction, NegotiatorDebrief, ObserverAnalysis

logger = logging.getLogger(__name__)

TextCallback = Callable[[str], Awaitable[None]]


@dataclass
class TurnResult:
    text: str
    action: NegotiationAction | None
    usage: CallUsage


class LLMRefusalError(RuntimeError):
    pass


class LLM(Protocol):
    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult: ...

    async def debrief(self, system: str, messages: list[dict[str, Any]]) -> tuple[NegotiatorDebrief, CallUsage]: ...

    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]: ...


def _usage(model: str, usage: Any) -> CallUsage:
    return CallUsage(
        model=model,
        input_tokens=usage.input_tokens or 0,
        cache_write_tokens=usage.cache_creation_input_tokens or 0,
        cache_read_tokens=usage.cache_read_input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
    )


def _cached_system(system: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


def _check_refusal(message: Any, what: str) -> None:
    if message.stop_reason == "refusal":
        details = getattr(message, "stop_details", None)
        explanation = getattr(details, "explanation", None) or "no explanation given"
        raise LLMRefusalError(f"The {what} declined to respond ({explanation}).")


def _friendly_auth_errors(fn: Any) -> Any:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return await fn(*args, **kwargs)
        except AuthenticationError as exc:
            raise RuntimeError(
                f"The Claude API rejected the key in {config.KEY_FILE.name} (401). "
                "Check the key, then start a new run; no restart is needed."
            ) from exc

    return wrapper


class AnthropicLLM:
    def __init__(self, client: AsyncAnthropic) -> None:
        self._client = client

    @_friendly_auth_errors
    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult:
        async with self._client.messages.stream(
            model=config.NEGOTIATOR_MODEL,
            max_tokens=config.NEGOTIATOR_MAX_TOKENS,
            system=_cached_system(system),
            messages=messages,  # type: ignore[arg-type]
            tools=[NEGOTIATION_ACTION_TOOL],  # type: ignore[list-item]
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            cache_control={"type": "ephemeral"},
        ) as stream:
            async for chunk in stream.text_stream:
                await on_text(chunk)
            final = await stream.get_final_message()

        _check_refusal(final, "negotiator")
        text = "".join(b.text for b in final.content if b.type == "text").strip()
        action = None
        for block in final.content:
            if block.type == "tool_use" and block.name == ACTION_TOOL_NAME:
                args = block.input if isinstance(block.input, dict) else {}
                action = NegotiationAction(
                    type=args.get("action", "walk_away"),
                    deal_terms=str(args.get("deal_terms", "")),
                    tool_use_id=block.id,
                )
                break

        usage = _usage(final.model, final.usage)
        logger.info(
            "negotiator turn: in=%d cache_write=%d cache_read=%d out=%d",
            usage.input_tokens,
            usage.cache_write_tokens,
            usage.cache_read_tokens,
            usage.output_tokens,
        )
        return TurnResult(text=text, action=action, usage=usage)

    @_friendly_auth_errors
    async def debrief(self, system: str, messages: list[dict[str, Any]]) -> tuple[NegotiatorDebrief, CallUsage]:
        response = await self._client.messages.parse(
            model=config.NEGOTIATOR_MODEL,
            max_tokens=config.DEBRIEF_MAX_TOKENS,
            system=_cached_system(system),
            messages=messages,  # type: ignore[arg-type]
            tools=[NEGOTIATION_ACTION_TOOL],  # type: ignore[list-item]
            tool_choice={"type": "none"},
            output_format=NegotiatorDebrief,
        )
        _check_refusal(response, "negotiator debrief")
        if response.parsed_output is None:
            raise RuntimeError(f"Debrief could not be parsed (stop_reason={response.stop_reason})")
        return response.parsed_output, _usage(response.model, response.usage)

    @_friendly_auth_errors
    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]:
        async with self._client.beta.messages.stream(
            model=config.OBSERVER_MODEL,
            max_tokens=config.OBSERVER_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user_message}],
            thinking={"type": "adaptive"},
            output_config={"effort": config.OBSERVER_EFFORT},
            output_format=ObserverAnalysis,
            betas=config.OBSERVER_BETAS,
            fallbacks="default",
        ) as stream:
            final = await stream.get_final_message()

        _check_refusal(final, "observer")
        if final.parsed_output is None:
            raise RuntimeError(f"Observer analysis could not be parsed (stop_reason={final.stop_reason})")
        return final.parsed_output, _usage(final.model, final.usage)


def default_llm() -> AnthropicLLM:
    return AnthropicLLM(AsyncAnthropic(api_key=config.load_api_key()))

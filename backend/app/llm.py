"""The engine's only dependency on the Claude API.

`LLM` is a small protocol so tests can swap in a scripted fake without touching
the network (or the API key).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import functools

from anthropic import (
    APIConnectionError,
    APITimeoutError,
    AsyncAnthropic,
    AsyncAnthropicBedrock,
    AuthenticationError,
    InternalServerError,
    PermissionDeniedError,
)
from pydantic import BaseModel

from . import config
from .costs import canonical_model
from .prompts import ACTION_TOOL_NAME, NEGOTIATION_ACTION_TOOL
from .schemas import CallUsage, NegotiationAction, NegotiatorDebrief, ObserverAnalysis

logger = logging.getLogger(__name__)

TextCallback = Callable[[str], Awaitable[None]]
T = TypeVar("T", bound=BaseModel)


@dataclass
class TurnResult:
    text: str
    action: NegotiationAction | None
    usage: CallUsage
    thinking: list[dict[str, Any]] = field(default_factory=list)


class LLMRefusalError(RuntimeError):
    pass


class LLM(Protocol):
    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult: ...

    async def debrief(self, system: str, messages: list[dict[str, Any]]) -> tuple[NegotiatorDebrief, CallUsage]: ...

    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]: ...

    async def structured(
        self, system: str, user_message: str, output_format: type[T], *, max_tokens: int, effort: str
    ) -> tuple[T, CallUsage]: ...


def _usage(model: str, usage: Any, requested_model: str) -> CallUsage:
    # Bedrock may report the model under a different name; fall back to what we asked for
    # so every call can be priced.
    if canonical_model(model or "") not in config.PRICING:
        model = requested_model
    return CallUsage(
        model=model,
        input_tokens=usage.input_tokens or 0,
        cache_write_tokens=usage.cache_creation_input_tokens or 0,
        cache_read_tokens=usage.cache_read_input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
    )


def _cached_system(system: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


def _cache_conversation(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark the end of the conversation as a cache breakpoint.

    An explicit block-level breakpoint (rather than top-level automatic caching, which
    Bedrock rejects) so the history is cached with both providers.
    """
    if not messages:
        return messages
    *rest, last = messages
    content = last["content"]
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else [dict(b) for b in content]
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return [*rest, {**last, "content": blocks}]


def _check_refusal(message: Any, what: str) -> None:
    if message.stop_reason == "refusal":
        details = getattr(message, "stop_details", None)
        explanation = getattr(details, "explanation", None) or "no explanation given"
        raise LLMRefusalError(f"The {what} declined to respond ({explanation}).")


# A call that sends nothing for this long is treated as stalled and retried, instead of
# waiting out the SDK's 10-minute default (a stall once took out half a batch).
CALL_TIMEOUT = 180.0  # seconds; a plain number, since the SDK rejects httpx Timeout objects
TRANSIENT_RETRIES = 2
TRANSIENT_ERRORS = (APITimeoutError, APIConnectionError, InternalServerError)


def _retry_transient(fn: Any) -> Any:
    """Retry timeouts, dropped connections and 5xx/overloaded responses, with backoff."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        for attempt in range(TRANSIENT_RETRIES + 1):
            try:
                return await fn(*args, **kwargs)
            except TRANSIENT_ERRORS as exc:
                if attempt == TRANSIENT_RETRIES:
                    raise
                logger.warning("%s failed (%s); retrying", fn.__name__, exc.__class__.__name__)
                await asyncio.sleep(2 * 3**attempt)
        raise AssertionError("unreachable")

    return wrapper


def _friendly_auth_errors(fn: Any) -> Any:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return await fn(*args, **kwargs)
        except AuthenticationError as exc:
            service = "Harvard AI gateway" if config.PROVIDER == "harvard" else "Claude API"
            raise RuntimeError(
                f"The {service} rejected the API key (401; from {config.KEY_FILE.name} or ANTHROPIC_API_KEY). "
                "Check the key, then start a new run; no restart is needed."
            ) from exc
        except PermissionDeniedError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            reason = body.get("message") or (body.get("error") or {}).get("message") or str(exc)
            raise RuntimeError(f"Request refused (403): {reason}") from exc

    return wrapper


class HarvardBedrockClient(AsyncAnthropicBedrock):
    """Bedrock client for the HUIT AI Services gateway.

    The gateway exposes Bedrock's /model/{id}/invoke(-with-response-stream) paths and
    authenticates with a Harvard API Portal key in the x-api-key header, so requests
    are sent unsigned instead of with AWS SigV4.
    """

    def __init__(self, api_key: str, base_url: str) -> None:
        super().__init__(
            aws_region="us-east-1", base_url=base_url, default_headers={"x-api-key": api_key}, timeout=CALL_TIMEOUT
        )

    async def _prepare_request(self, request: Any) -> None:
        return None  # Skip AWS signing; x-api-key is already in the default headers.


def negotiator_thinking() -> dict[str, Any]:
    """Haiku 4.5 needs a fixed budget; newer models reject one and take an effort level."""
    if config.NEGOTIATOR_BUDGET_THINKING:
        return {"thinking": {"type": "enabled", "budget_tokens": config.NEGOTIATOR_THINKING_BUDGET}}
    return {"thinking": {"type": "adaptive"}, "output_config": {"effort": config.NEGOTIATOR_EFFORT}}


class AnthropicLLM:
    def __init__(
        self,
        client: AsyncAnthropic | AsyncAnthropicBedrock,
        *,
        server_fallbacks: bool = True,
    ) -> None:
        self._client = client
        # Server-side refusal fallbacks are a Claude API feature; Bedrock doesn't offer them.
        self._server_fallbacks = server_fallbacks

    @_friendly_auth_errors
    @_retry_transient
    async def negotiator_turn(self, system: str, messages: list[dict[str, Any]], on_text: TextCallback) -> TurnResult:
        async with self._client.messages.stream(
            model=config.NEGOTIATOR_MODEL,
            max_tokens=config.NEGOTIATOR_MAX_TOKENS,
            system=_cached_system(system),
            messages=_cache_conversation(messages),  # type: ignore[arg-type]
            tools=[NEGOTIATION_ACTION_TOOL],  # type: ignore[list-item]
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            **negotiator_thinking(),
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
                action_type = args.get("action", "walk_away")
                action = NegotiationAction(
                    type=action_type,
                    # Only proposals carry terms; the model sometimes leaves junk in the field otherwise.
                    deal_terms=str(args.get("deal_terms", "")).strip() if action_type == "propose_final_deal" else "",
                    tool_use_id=block.id,
                )
                break
        thinking = [b.model_dump(exclude_none=True) for b in final.content if b.type in ("thinking", "redacted_thinking")]

        usage = _usage(final.model, final.usage, config.NEGOTIATOR_MODEL)
        logger.info(
            "negotiator turn: in=%d cache_write=%d cache_read=%d out=%d",
            usage.input_tokens,
            usage.cache_write_tokens,
            usage.cache_read_tokens,
            usage.output_tokens,
        )
        return TurnResult(text=text, action=action, usage=usage, thinking=thinking)

    @_friendly_auth_errors
    @_retry_transient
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
        return response.parsed_output, _usage(response.model, response.usage, config.NEGOTIATOR_MODEL)

    @_friendly_auth_errors
    @_retry_transient
    async def observe(self, system: str, user_message: str) -> tuple[ObserverAnalysis, CallUsage]:
        params: dict[str, Any] = dict(
            model=config.OBSERVER_MODEL,
            max_tokens=config.OBSERVER_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user_message}],
            thinking={"type": "adaptive"},
            output_config={"effort": config.OBSERVER_EFFORT},
            output_format=ObserverAnalysis,
        )
        if self._server_fallbacks:
            stream_ctx = self._client.beta.messages.stream(**params, betas=config.OBSERVER_BETAS, fallbacks="default")
        else:
            stream_ctx = self._client.messages.stream(**params)
        async with stream_ctx as stream:
            final = await stream.get_final_message()

        _check_refusal(final, "observer")
        if final.parsed_output is None:
            raise RuntimeError(f"Observer analysis could not be parsed (stop_reason={final.stop_reason})")
        return final.parsed_output, _usage(final.model, final.usage, config.OBSERVER_MODEL)

    @_friendly_auth_errors
    @_retry_transient
    async def structured(
        self, system: str, user_message: str, output_format: type[T], *, max_tokens: int, effort: str
    ) -> tuple[T, CallUsage]:
        """One Sonnet call returning a parsed Pydantic object (case analysis, synthesis, quiz, ...)."""
        params: dict[str, Any] = dict(
            model=config.OBSERVER_MODEL,
            max_tokens=max_tokens,
            system=_cached_system(system),
            messages=[{"role": "user", "content": user_message}],
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            output_format=output_format,
        )
        async with self._client.messages.stream(**params) as stream:
            final = await stream.get_final_message()

        what = output_format.__name__.removesuffix("Out").lower()
        _check_refusal(final, what)
        if final.parsed_output is None:
            raise RuntimeError(f"The {what} response could not be parsed (stop_reason={final.stop_reason})")
        usage = _usage(final.model, final.usage, config.OBSERVER_MODEL)
        logger.info("structured %s: in=%d cache_read=%d out=%d", what, usage.input_tokens, usage.cache_read_tokens, usage.output_tokens)
        return final.parsed_output, usage


def default_llm() -> AnthropicLLM:
    key = config.load_api_key()
    if config.PROVIDER == "harvard":
        return AnthropicLLM(
            HarvardBedrockClient(key, config.HARVARD_BASE_URL), server_fallbacks=False
        )
    return AnthropicLLM(AsyncAnthropic(api_key=key, timeout=CALL_TIMEOUT), server_fallbacks=True)

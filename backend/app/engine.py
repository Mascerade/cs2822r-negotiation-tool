"""Negotiation engine: runs one simulation as a background task.

Every state change is recorded as an event in an append-only log. SSE clients
replay that log from any point, so reconnecting never loses anything.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from . import prompts
from .costs import cost_entry, summarize
from .llm import LLM
from .schemas import (
    CallUsage,
    CostAgent,
    CostPhase,
    EndReason,
    NegotiationAction,
    Proposal,
    RoleKey,
    Run,
    RunSetup,
    RunStatus,
    TranscriptEntry,
    other_role,
)
from .storage import RunStore

logger = logging.getLogger(__name__)

TERMINAL_STATUSES: set[RunStatus] = {"complete", "error"}


class RunStateError(RuntimeError):
    """A control request that doesn't fit the run's current state."""


class RunController:
    def __init__(self, run: Run, llm: LLM, store: RunStore, *, analyze: bool = True) -> None:
        self.run = run
        self.llm = llm
        self.store = store
        # v2 simulations keep the debriefs but skip the per-run observer; the case synthesis reads them all.
        self.analyze = analyze
        self.events: list[dict[str, Any]] = []
        self._changed = asyncio.Condition()
        self._resume = asyncio.Event()
        self._resume.set()
        self._pause_requested = False
        self._stop_requested = False
        self._turn_task: asyncio.Task[Any] | None = None
        self.task: asyncio.Task[None] | None = None

    # ------------------------------------------------------------------ events

    async def emit(self, type_: str, **data: Any) -> None:
        self.events.append({"id": len(self.events), "type": type_, **data})
        async with self._changed:
            self._changed.notify_all()

    async def subscribe(self, after: int = -1, heartbeat: float = 15.0) -> AsyncIterator[dict[str, Any] | None]:
        """Yield events with id > `after`, then live ones. Yields None as a heartbeat."""
        index = after + 1
        while True:
            while index < len(self.events):
                event = self.events[index]
                index += 1
                yield event
                if event["type"] == "done":
                    return
            try:
                async with self._changed:
                    await asyncio.wait_for(self._changed.wait_for(lambda: len(self.events) > index), heartbeat)
            except TimeoutError:
                yield None

    async def _set_status(self, status: RunStatus) -> None:
        self.run.status = status
        await self.emit("status", status=status, end_reason=self.run.end_reason)

    # ---------------------------------------------------------------- controls

    def start(self) -> None:
        self.task = asyncio.create_task(self._main(), name=f"run-{self.run.id}")

    async def pause(self) -> None:
        if self.run.status not in ("running", "pausing"):
            raise RunStateError(f"Cannot pause a run that is {self.run.status}")
        self._pause_requested = True
        self._resume.clear()
        if self.run.status == "running":
            await self._set_status("pausing")

    async def resume(self) -> None:
        if self.run.status not in ("paused", "pausing"):
            raise RunStateError(f"Cannot resume a run that is {self.run.status}")
        self._pause_requested = False
        self._resume.set()
        await self._set_status("running")

    async def add_note(self, target: RoleKey, text: str) -> TranscriptEntry:
        if self.run.status != "paused":
            raise RunStateError("Coach notes can only be added while the run is paused")
        entry = TranscriptEntry(kind="coach_note", role=target, round=max(self.run.current_round, 1), text=text.strip())
        self.run.transcript.append(entry)
        await self.emit("coach_note", entry=entry.model_dump(mode="json"))
        return entry

    async def stop(self) -> None:
        if self.run.status not in ("running", "pausing", "paused"):
            raise RunStateError(f"Cannot stop a run that is {self.run.status}")
        self._stop_requested = True
        self._resume.set()
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()

    # -------------------------------------------------------------- main loop

    async def _main(self) -> None:
        try:
            await self._negotiate()
            await self._persist()
            await self._wrap_up()
            await self._set_status("complete")
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            logger.exception("run %s failed", self.run.id)
            self.run.error = str(exc) or exc.__class__.__name__
            if self.run.end_reason is None:
                self.run.end_reason = "error"
            await self.emit("error", message=self.run.error)
            await self._set_status("error")
        finally:
            await self._persist()
            await self.emit("done")

    async def _persist(self) -> None:
        try:
            await asyncio.to_thread(self.store.save, self.run)
        except Exception:  # noqa: BLE001
            logger.exception("failed to save run %s", self.run.id)

    async def _negotiate(self) -> None:
        setup = self.run.setup
        order: list[RoleKey] = [setup.opening_role, other_role(setup.opening_role)]
        for round_no in range(1, setup.max_rounds + 1):
            self.run.current_round = round_no
            await self.emit("round_start", round=round_no)
            try:
                for speaker in order:
                    await self._wait_if_paused()
                    if self._stop_requested:
                        await self._end("stopped")
                        return
                    finished = await self._take_turn(speaker, round_no)
                    if finished:
                        return
            finally:
                await self._emit_round_cost(round_no)
        await self._end("max_rounds")

    async def _wait_if_paused(self) -> None:
        if self._pause_requested and not self._stop_requested:
            await self._set_status("paused")
            await self._persist()
            await self._resume.wait()

    async def _end(self, reason: EndReason) -> None:
        self.run.end_reason = reason
        await self.emit("ended", end_reason=reason, agreement_terms=self.run.agreement_terms)

    async def _take_turn(self, speaker: RoleKey, round_no: int) -> bool:
        """Run one negotiator turn. Returns True when the negotiation is over."""
        setup = self.run.setup
        system = prompts.negotiator_system(setup, speaker)
        messages = prompts.negotiator_messages(setup, self.run.transcript, speaker, next_round=round_no)

        await self.emit("message_start", role=speaker, round=round_no)

        async def on_text(chunk: str) -> None:
            await self.emit("token", role=speaker, text=chunk)

        self._turn_task = asyncio.create_task(self.llm.negotiator_turn(system, messages, on_text))
        await asyncio.wait({self._turn_task})
        task, self._turn_task = self._turn_task, None
        if task.cancelled():
            await self.emit("message_discarded", role=speaker)
            await self._end("stopped")
            return True
        result = task.result()  # re-raises API errors into _main

        await self._record_cost(result.usage, phase="turn", agent=speaker, round=round_no)
        action = self._apply_action(speaker, round_no, result.action)
        entry = TranscriptEntry(
            kind="message", role=speaker, round=round_no, text=result.text, action=action, thinking=result.thinking
        )
        self.run.transcript.append(entry)
        await self.emit(
            "message_end",
            entry=entry.model_dump(mode="json"),
            pending_proposal=self.run.pending_proposal.model_dump(mode="json") if self.run.pending_proposal else None,
        )

        if action and action.valid and action.type == "accept_deal":
            await self._end("agreement")
            return True
        if action and action.type == "walk_away":
            await self._end("walk_away")
            return True
        if self._stop_requested:
            await self._end("stopped")
            return True
        return False

    def _apply_action(self, speaker: RoleKey, round_no: int, action: NegotiationAction | None) -> NegotiationAction | None:
        if action is None:
            return None
        pending = self.run.pending_proposal
        from_other = pending is not None and pending.role != speaker
        if action.type == "propose_final_deal":
            self.run.pending_proposal = Proposal(role=speaker, terms=action.deal_terms, round=round_no)
        elif action.type == "accept_deal":
            if from_other and pending:
                self.run.agreement_terms = pending.terms
                self.run.pending_proposal = None
            else:
                action.valid = False
        elif action.type == "reject_deal":
            if from_other:
                self.run.pending_proposal = None
            else:
                action.valid = False
        if not action.tool_use_id:
            action.tool_use_id = f"toolu_{uuid.uuid4().hex[:24]}"
        return action

    # ------------------------------------------------------------------ costs

    async def _record_cost(self, usage: CallUsage, *, phase: CostPhase, agent: CostAgent, round: int | None = None) -> None:
        entry = cost_entry(usage, phase=phase, agent=agent, round=round)
        self.run.costs.append(entry)
        self.run.cost_summary = summarize(self.run.costs)
        await self.emit(
            "cost",
            entry=entry.model_dump(mode="json"),
            summary=self.run.cost_summary.model_dump(mode="json"),
        )

    async def _emit_round_cost(self, round_no: int) -> None:
        round_cost = next((r for r in self.run.cost_summary.by_round if r.round == round_no), None)
        if round_cost is None:
            return
        await self.emit(
            "round_cost",
            round_cost=round_cost.model_dump(mode="json"),
            summary=self.run.cost_summary.model_dump(mode="json"),
        )

    # ---------------------------------------------------------------- wrap-up

    async def _wrap_up(self) -> None:
        setup = self.run.setup
        end_reason = self.run.end_reason or "error"
        if not any(e.kind == "message" for e in self.run.transcript):
            await self.emit("warning", message="No messages were exchanged, so there is nothing to analyze.")
            return

        await self._set_status("debriefing")
        closing = prompts.debrief_request(setup, end_reason, self.run.agreement_terms)

        async def debrief(role: RoleKey) -> None:
            system = prompts.negotiator_system(setup, role)
            messages = prompts.negotiator_messages(setup, self.run.transcript, role, next_round=None, closing_note=closing)
            result, usage = await self.llm.debrief(system, messages)
            self.run.debriefs[role] = result
            await self._record_cost(usage, phase="debrief", agent=role)
            await self.emit("debrief", role=role, debrief=result.model_dump(mode="json"))

        results = await asyncio.gather(debrief("a"), debrief("b"), return_exceptions=True)
        for role, outcome in zip(("a", "b"), results):
            if isinstance(outcome, BaseException):
                logger.warning("debrief for %s failed: %s", role, outcome)
                await self.emit("warning", message=f"Debrief from {setup.roles[role].name} failed: {outcome}")  # type: ignore[index]

        if not self.analyze:
            return
        await self._set_status("analyzing")
        analysis, usage = await self.llm.observe(
            prompts.observer_system(setup),
            prompts.observer_user_message(
                setup, self.run.transcript, self.run.debriefs, end_reason, self.run.agreement_terms
            ),
        )
        self.run.analysis = analysis
        await self._record_cost(usage, phase="observer", agent="observer")
        await self.emit("analysis", analysis=analysis.model_dump(mode="json"))


class RunRegistry:
    """In-memory map of live runs, backed by the JSON store for finished ones."""

    def __init__(self, llm_factory: Any, store: RunStore) -> None:
        # Called once per run, so a corrected API key takes effect without a restart.
        self._llm_factory = llm_factory
        self.store = store
        self.live: dict[str, RunController] = {}

    def create(
        self,
        setup: RunSetup,
        *,
        analyze: bool = True,
        case_id: str | None = None,
        experiment_id: str | None = None,
    ) -> RunController:
        run = Run(id=uuid.uuid4().hex[:12], setup=setup, case_id=case_id, experiment_id=experiment_id)
        controller = RunController(run, self._llm_factory(), self.store, analyze=analyze)
        self.live[run.id] = controller
        self.store.save(run)
        controller.start()
        return controller

    def get_run(self, run_id: str) -> Run | None:
        if run_id in self.live:
            return self.live[run_id].run
        run = self.store.load(run_id)
        if run and run.status not in TERMINAL_STATUSES:
            # Saved mid-flight by a previous server process that has since exited.
            run.status = "error"
            run.error = run.error or "The server restarted while this run was in progress."
            run.end_reason = run.end_reason or "error"
        return run

    def controller(self, run_id: str) -> RunController | None:
        return self.live.get(run_id)

    async def shutdown(self) -> None:
        tasks = [c.task for c in self.live.values() if c.task and not c.task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

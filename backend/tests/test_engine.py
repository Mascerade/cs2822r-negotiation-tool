from __future__ import annotations

import asyncio

import pytest

from app.engine import RunController, RunStateError
from app.schemas import Run
from app.storage import RunStore

from .fakes import FakeLLM, ScriptedTurn

pytestmark = pytest.mark.asyncio


def make_controller(setup, script, tmp_path) -> tuple[RunController, FakeLLM, RunStore]:
    llm = FakeLLM(script=script)
    store = RunStore(tmp_path)
    run = Run(id="abc123", setup=setup)
    return RunController(run, llm, store), llm, store


async def run_to_end(controller: RunController) -> None:
    controller.start()
    assert controller.task is not None
    await asyncio.wait_for(controller.task, timeout=5)


def event_types(controller):
    return [e["type"] for e in controller.events]


async def test_runs_to_max_rounds_and_alternates(setup_factory, tmp_path):
    setup = setup_factory(max_rounds=2, opening_role="b")
    controller, llm, store = make_controller(setup, [], tmp_path)
    await run_to_end(controller)
    run = controller.run
    assert run.end_reason == "max_rounds"
    assert run.status == "complete"
    assert [e.role for e in run.transcript] == ["b", "a", "b", "a"]
    assert len(llm.debrief_calls) == 2 and len(llm.observer_calls) == 1
    assert set(run.debriefs) == {"a", "b"} and run.analysis is not None
    assert event_types(controller)[-1] == "done"
    saved = store.load("abc123")
    assert saved is not None and saved.status == "complete" and saved.analysis is not None


async def test_agreement_ends_early(setup_factory, tmp_path):
    script = [
        ScriptedTurn("We propose terms.", action="propose_final_deal", terms="Hire 200 locals"),
        ScriptedTurn("Accepted.", action="accept_deal"),
    ]
    controller, _, _ = make_controller(setup_factory(), script, tmp_path)
    await run_to_end(controller)
    run = controller.run
    assert run.end_reason == "agreement"
    assert run.agreement_terms == "Hire 200 locals"
    assert len(run.transcript) == 2


async def test_accept_without_proposal_is_invalid_and_continues(setup_factory, tmp_path):
    script = [ScriptedTurn("I accept!", action="accept_deal")]
    controller, _, _ = make_controller(setup_factory(max_rounds=1), script, tmp_path)
    await run_to_end(controller)
    first = controller.run.transcript[0]
    assert first.action is not None and first.action.valid is False
    assert controller.run.end_reason == "max_rounds"


async def test_accepting_own_proposal_is_invalid(setup_factory, tmp_path):
    script = [
        ScriptedTurn("Offer.", action="propose_final_deal", terms="X"),
        ScriptedTurn("Hmm."),
        ScriptedTurn("I accept my own offer.", action="accept_deal"),
    ]
    controller, _, _ = make_controller(setup_factory(max_rounds=2), script, tmp_path)
    await run_to_end(controller)
    assert controller.run.transcript[2].action.valid is False  # type: ignore[union-attr]
    assert controller.run.end_reason == "max_rounds"


async def test_counter_proposal_replaces_pending(setup_factory, tmp_path):
    script = [
        ScriptedTurn("Offer.", action="propose_final_deal", terms="X"),
        ScriptedTurn("Counter.", action="propose_final_deal", terms="Y"),
        ScriptedTurn("Fine.", action="accept_deal"),
    ]
    controller, _, _ = make_controller(setup_factory(), script, tmp_path)
    await run_to_end(controller)
    assert controller.run.agreement_terms == "Y"


async def test_walk_away(setup_factory, tmp_path):
    script = [ScriptedTurn("Opening."), ScriptedTurn("I'm leaving.", action="walk_away")]
    controller, _, _ = make_controller(setup_factory(), script, tmp_path)
    await run_to_end(controller)
    assert controller.run.end_reason == "walk_away"
    assert len(controller.run.transcript) == 2


async def test_pause_note_resume(setup_factory, tmp_path):
    gate = asyncio.Event()
    script = [ScriptedTurn("First.", gate=gate), ScriptedTurn("Second.")]
    controller, llm, _ = make_controller(setup_factory(max_rounds=1), script, tmp_path)
    controller.start()
    await asyncio.sleep(0.01)

    with pytest.raises(RunStateError):
        await controller.add_note("b", "too early")
    await controller.pause()
    assert controller.run.status == "pausing"
    gate.set()
    for _ in range(100):
        if controller.run.status == "paused":
            break
        await asyncio.sleep(0.01)
    assert controller.run.status == "paused"
    assert len(controller.run.transcript) == 1  # pause took effect after the in-flight message

    await controller.add_note("b", "Ask about storage capacity")
    await controller.resume()
    await asyncio.wait_for(controller.task, timeout=5)  # type: ignore[arg-type]

    kinds = [(e.kind, e.role) for e in controller.run.transcript]
    assert kinds == [("message", "a"), ("coach_note", "b"), ("message", "b")]
    assert "Ask about storage capacity" in str(llm.calls[1]["messages"])


async def test_stop_mid_turn_discards_partial_and_still_analyzes(setup_factory, tmp_path):
    gate = asyncio.Event()  # never set: the second turn hangs until cancelled
    script = [ScriptedTurn("First."), ScriptedTurn("Half a sentence", gate=gate)]
    controller, llm, _ = make_controller(setup_factory(), script, tmp_path)
    controller.start()
    for _ in range(100):
        if len(llm.calls) == 2:
            break
        await asyncio.sleep(0.01)
    await controller.stop()
    await asyncio.wait_for(controller.task, timeout=5)  # type: ignore[arg-type]

    run = controller.run
    assert run.end_reason == "stopped"
    assert len(run.transcript) == 1
    assert "message_discarded" in event_types(controller)
    assert run.analysis is not None


async def test_stop_before_any_message_skips_analysis(setup_factory, tmp_path):
    gate = asyncio.Event()
    controller, llm, _ = make_controller(setup_factory(), [ScriptedTurn("...", gate=gate)], tmp_path)
    controller.start()
    await asyncio.sleep(0.01)
    await controller.stop()
    await asyncio.wait_for(controller.task, timeout=5)  # type: ignore[arg-type]
    assert controller.run.status == "complete"
    assert llm.observer_calls == [] and controller.run.analysis is None


async def test_cost_events_per_round(setup_factory, tmp_path):
    controller, _, _ = make_controller(setup_factory(max_rounds=2), [], tmp_path)
    await run_to_end(controller)
    round_costs = [e["round_cost"] for e in controller.events if e["type"] == "round_cost"]
    assert [r["round"] for r in round_costs] == [1, 2]
    assert round_costs[1]["cumulative_usd"] == pytest.approx(round_costs[0]["total_usd"] + round_costs[1]["total_usd"])
    summary = controller.run.cost_summary
    assert summary.total_usd == pytest.approx(sum(c.usd for c in controller.run.costs))
    assert summary.by_agent["observer"] > 0 and summary.by_phase["debrief"] > 0
    assert summary.cache_savings_usd > 0
    assert len(controller.run.costs) == 4 + 2 + 1


async def test_llm_error_marks_run_error(setup_factory, tmp_path):
    class Boom(FakeLLM):
        async def negotiator_turn(self, system, messages, on_text):
            raise RuntimeError("API exploded")

    llm = Boom(script=[])
    controller = RunController(Run(id="abc123", setup=setup_factory()), llm, RunStore(tmp_path))
    await run_to_end(controller)
    assert controller.run.status == "error"
    assert controller.run.error == "API exploded"
    assert "error" in event_types(controller)


async def test_subscribe_replays_from_offset(setup_factory, tmp_path):
    controller, _, _ = make_controller(setup_factory(max_rounds=1), [], tmp_path)
    await run_to_end(controller)
    replay = [e async for e in controller.subscribe(after=4) if e is not None]
    assert replay[0]["id"] == 5
    assert replay[-1]["type"] == "done"

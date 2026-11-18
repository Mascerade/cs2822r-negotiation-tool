"""v2 case engine: analysis, exploration, learning material and strategy tests for one case.

Like RunController, every state change is appended to an event log that SSE clients
replay. Simulations are ordinary v1 runs created through the RunRegistry, so the
drill-down chat view (pause, coach notes) works unchanged.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from . import case_prompts as cp
from . import config
from .case_builders import (
    apply_analysis,
    apply_design,
    build_graph,
    build_prediction,
    build_quiz,
    build_synthesis,
    strategy_from_out,
)
from .case_schemas import (
    AnalystOut,
    BriefMessage,
    BriefReplyOut,
    Case,
    CaseDocument,
    DesignerOut,
    Experiment,
    ExploreSettings,
    GraphOut,
    MatchOut,
    PredictionOut,
    PrincipalKey,
    QuizAnswer,
    QuizOut,
    SimOutcome,
    StrategyTest,
    SynthesisOut,
)
from .case_store import CaseStore
from .costs import cost_entry
from .engine import RunController, RunRegistry, RunStateError
from .experiments import build_run_setup, plan_experiments, profiles_by_plausibility
from .llm import LLM
from .schemas import CostPhase, Run

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

BUSY_STATUSES = {"analyzing", "designing", "simulating", "synthesizing"}


class CaseStateError(RuntimeError):
    """A request that doesn't fit the case's current state."""


class CaseController:
    def __init__(self, case: Case, llm: LLM, store: CaseStore, runs: RunRegistry) -> None:
        self.case = case
        self.llm = llm
        self.store = store
        self.runs = runs
        self.events: list[dict[str, Any]] = []
        self._changed = asyncio.Condition()
        self.task: asyncio.Task[None] | None = None
        self._side_tasks: set[asyncio.Task[Any]] = set()
        self._sims: dict[str, RunController] = {}
        self._stop_explore = False
        self._stop_tests: set[str] = set()
        self._brief_in_flight = False
        # Event ids restart at 0 in a new controller (e.g. after a server restart), so SSE ids
        # carry this epoch; a client reconnecting with another epoch's id gets a full replay.
        self.epoch = uuid.uuid4().hex[:8]

    # ------------------------------------------------------------------ events

    async def emit(self, type_: str, **data: Any) -> None:
        self.events.append({"id": len(self.events), "type": type_, **data})
        async with self._changed:
            self._changed.notify_all()

    async def subscribe(self, after: int = -1, heartbeat: float = 15.0) -> AsyncIterator[dict[str, Any] | None]:
        index = after + 1
        while True:
            while index < len(self.events):
                event = self.events[index]
                index += 1
                yield event
            try:
                async with self._changed:
                    await asyncio.wait_for(self._changed.wait_for(lambda: len(self.events) > index), heartbeat)
            except TimeoutError:
                yield None

    async def _save(self) -> None:
        try:
            await asyncio.to_thread(self.store.save, self.case)
        except Exception:  # noqa: BLE001
            logger.exception("failed to save case %s", self.case.id)

    async def _changed_state(self) -> None:
        await self._save()
        await self.emit("case_updated", status=self.case.status)

    async def _set_status(self, status: str, detail: str = "") -> None:
        self.case.status = status  # type: ignore[assignment]
        self.case.phase_detail = detail
        await self._changed_state()

    def _spawn(self, coro: Awaitable[Any]) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)  # type: ignore[arg-type]
        self._side_tasks.add(task)
        task.add_done_callback(self._side_tasks.discard)
        return task

    async def _call(self, phase: CostPhase, system: str, user: str, out: type[T], effort: str) -> T:
        result, usage = await self.llm.structured(system, user, out, max_tokens=config.CASE_MAX_TOKENS, effort=effort)
        self.case.costs.append(cost_entry(usage, phase=phase, agent="observer", requested_model=config.OBSERVER_MODEL))
        await self.emit("cost", total_usd=self.case.total_usd)
        return result

    async def _guard(self, coro: Awaitable[None]) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            logger.exception("case %s failed", self.case.id)
            self.case.error = str(exc) or exc.__class__.__name__
            await self.emit("error", message=self.case.error)
            await self._set_status("error")

    def _require(self, *statuses: str) -> None:
        if self.case.status not in statuses:
            raise CaseStateError(f"Not available while the case is {self.case.status}")

    def _runs_for(self, experiment_ids: list[str] | None = None) -> dict[str, Run]:
        runs: dict[str, Run] = {}
        for exp in self.case.experiments:
            if exp.run_id and (experiment_ids is None or exp.id in experiment_ids):
                run = self.runs.get_run(exp.run_id)
                if run is not None:
                    runs[exp.run_id] = run
        return runs

    # ---------------------------------------------------------------- analysis

    def start_analysis(self) -> None:
        self.task = asyncio.create_task(self._guard(self._analyze()), name=f"case-{self.case.id}")

    async def _analyze(self) -> None:
        await self._set_status("analyzing", "Reading your materials")
        out = await self._call("analysis", cp.ANALYST_SYSTEM, cp.analyst_user_message(self.case), AnalystOut, config.CASE_EFFORT_HIGH)
        apply_analysis(self.case, out)
        await self._set_status("ready")

    async def retry(self) -> Case:
        """After an error: redo the analysis if it never finished, otherwise go back to ready to explore again."""
        self._require("error")
        self.case.error = None
        if self.case.model is None:
            self.start_analysis()
            return self.case
        self.case.profiles, self.case.strategies, self.case.experiments = [], [], []
        self.case.synthesis, self.case.quiz, self.case.graph = None, None, None
        self.case.quiz_status = self.case.graph_status = "pending"
        self.case.stage = "explore"
        await self._set_status("ready")
        return self.case

    async def set_side(self, side: PrincipalKey) -> Case:
        self._require("ready")
        self.case.user_side = side
        self.case.brief = []
        await self._changed_state()
        return self.case

    async def brief(self, text: str) -> list[BriefMessage]:
        self._require("ready")
        message = BriefMessage(role="user", text=text.strip())
        # Render the prompt with the new message, but only keep it once the reply arrives,
        # so a failed call never leaves two user turns in a row.
        pending = self.case.model_copy(update={"brief": [*self.case.brief, message]})
        self._brief_in_flight = True
        try:
            reply = await self._call(
                "brief", cp.brief_system(pending), cp.brief_user_message(pending), BriefReplyOut, config.CASE_EFFORT_MEDIUM
            )
        finally:
            self._brief_in_flight = False
        self.case.brief += [message, BriefMessage(role="assistant", text=reply.reply)]
        await self._changed_state()
        return self.case.brief

    # ------------------------------------------------------------- exploration

    def explore(self, settings: ExploreSettings) -> None:
        self._require("ready")
        self.case.settings = settings
        self._stop_explore = False
        self.case.status = "designing"
        self.task = asyncio.create_task(self._guard(self._explore()), name=f"case-{self.case.id}-explore")

    async def stop_exploration(self) -> None:
        self._require("designing", "simulating")
        self._stop_explore = True
        if self.case.status == "designing" and self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.case.profiles, self.case.strategies, self.case.experiments = [], [], []
            await self._set_status("ready")
            return
        await self._stop_sims([e.id for e in self.case.experiments])

    async def _explore(self) -> None:
        case = self.case
        await self._set_status("designing", "Designing experiments")
        out = await self._call("design", cp.DESIGNER_SYSTEM, cp.designer_user_message(case), DesignerOut, config.CASE_EFFORT_MEDIUM)
        apply_design(case, out)
        case.experiments = plan_experiments(case, case.settings.n_sims)

        await self._set_status("simulating", f"Running {len(case.experiments)} simulations")
        await self._run_experiments(case.experiments, stop=lambda: self._stop_explore)
        finished = [e for e in case.experiments if e.status == "complete"]
        if not finished:
            if self._stop_explore:
                case.profiles, case.strategies, case.experiments = [], [], []
                await self._set_status("ready")
                return
            raise RuntimeError("None of the simulations finished. Check the API key and try again.")

        await self._set_status("synthesizing", "Drawing conclusions")
        synthesis = await self._call(
            "synthesis", cp.SYNTHESIZER_SYSTEM, cp.synthesizer_user_message(case, self._runs_for()), SynthesisOut, config.CASE_EFFORT_HIGH
        )
        case.synthesis = build_synthesis(case, synthesis)
        await self._set_status("explored")
        await self._prepare_learning()

    def retry_failed(self) -> None:
        """Rerun the simulations that failed, then redo the synthesis, quiz and map on the full set."""
        self._require("explored")
        if self.case.stage != "explore":
            raise CaseStateError("Results are already in use by later steps")
        failed = [e for e in self.case.experiments if e.status == "error" and self._designed(e)]
        if not failed:
            raise CaseStateError("No failed simulations")
        for exp in failed:
            exp.status, exp.error, exp.run_id, exp.current_round, exp.outcome = "queued", None, None, 0, None
        self._stop_explore = False
        self.case.status = "simulating"
        self.task = asyncio.create_task(self._guard(self._rerun(failed)), name=f"case-{self.case.id}-rerun")

    def _designed(self, exp: Experiment) -> bool:
        return any(s.id == exp.strategy_id and s.source == "designer" for s in self.case.strategies)

    async def _rerun(self, experiments: list[Experiment]) -> None:
        case = self.case
        await self._set_status("simulating", f"Rerunning {len(experiments)} simulations")
        await self._run_experiments(experiments, stop=lambda: self._stop_explore)
        await self._set_status("synthesizing", "Drawing conclusions")
        designed = [e.id for e in case.experiments if self._designed(e)]
        synthesis = await self._call(
            "synthesis",
            cp.SYNTHESIZER_SYSTEM,
            cp.synthesizer_user_message(case, self._runs_for(designed)),
            SynthesisOut,
            config.CASE_EFFORT_HIGH,
        )
        case.synthesis = build_synthesis(case, synthesis)
        case.quiz, case.graph = None, None
        case.quiz_status = case.graph_status = "pending"
        await self._set_status("explored")
        await self._prepare_learning()

    async def _run_experiments(self, experiments: list[Experiment], *, stop: Callable[[], bool]) -> None:
        semaphore = asyncio.Semaphore(config.SIM_CONCURRENCY)
        case = self.case

        async def run_one(exp: Experiment) -> None:
            async with semaphore:
                if stop():
                    exp.status = "stopped"
                    await self._changed_state()
                    return
                strategy = next(s for s in case.strategies if s.id == exp.strategy_id)
                profile = next(p for p in case.profiles if p.id == exp.profile_id)
                setup = build_run_setup(case, strategy, profile, opening=exp.opening, max_rounds=case.settings.max_rounds)
                controller = self.runs.create(setup, analyze=False, case_id=case.id, experiment_id=exp.id)
                self._sims[exp.id] = controller
                exp.run_id, exp.status = controller.run.id, "running"
                await self._changed_state()
                relay = asyncio.create_task(self._relay(exp, controller))
                try:
                    assert controller.task is not None
                    await controller.task
                finally:
                    relay.cancel()
                    self._sims.pop(exp.id, None)
                run = controller.run
                exp.current_round = run.current_round
                if run.status == "complete" and run.end_reason not in (None, "stopped") and not stop():
                    exp.status = "complete"
                    exp.outcome = SimOutcome(end_reason=run.end_reason, agreement_terms=run.agreement_terms, rounds=run.current_round)
                elif run.status == "complete":
                    exp.status = "stopped"
                else:
                    exp.status, exp.error = "error", run.error
                case.sim_costs_usd += run.cost_summary.total_usd
                await self._changed_state()

        await asyncio.gather(*(run_one(e) for e in experiments))

    async def _relay(self, exp: Experiment, controller: RunController) -> None:
        async for event in controller.subscribe():
            if event is None:
                continue
            if event["type"] == "round_start":
                exp.current_round = event["round"]
                await self.emit("sim_progress", experiment_id=exp.id, round=event["round"], run_status=controller.run.status)
            elif event["type"] == "status":
                await self.emit("sim_progress", experiment_id=exp.id, round=exp.current_round, run_status=event["status"])

    async def _stop_sims(self, experiment_ids: list[str]) -> None:
        for exp_id in experiment_ids:
            controller = self._sims.get(exp_id)
            if controller is None:
                continue
            try:
                await controller.stop()
            except RunStateError:
                pass

    # ---------------------------------------------------------------- learning

    async def _prepare_learning(self) -> None:
        jobs = []
        if self.case.quiz is None:
            jobs.append(self._generate_quiz())
        if self.case.graph is None:
            jobs.append(self._generate_graph())
        await asyncio.gather(*jobs)

    def prepare_learning(self) -> None:
        """Retry whichever of the quiz and the map is missing (after a failure)."""
        self._require("explored")
        if self.case.quiz_status == "working" or self.case.graph_status == "working":
            raise CaseStateError("Already being prepared")
        self._spawn(self._prepare_learning())

    async def _generate_quiz(self) -> None:
        self.case.quiz_status = "working"
        await self._changed_state()
        try:
            out = await self._call("quiz", cp.QUIZ_SYSTEM, cp.quiz_user_message(self.case), QuizOut, config.CASE_EFFORT_MEDIUM)
            self.case.quiz = build_quiz(self.case, out)
            self.case.quiz_status = "ready"
        except Exception as exc:  # noqa: BLE001
            logger.exception("quiz for case %s failed", self.case.id)
            self.case.quiz_status = "error"
            await self.emit("warning", message=f"The quiz could not be generated: {exc}")
        await self._changed_state()

    async def _generate_graph(self) -> None:
        self.case.graph_status = "working"
        await self._changed_state()
        try:
            out = await self._call("graph", cp.GRAPH_SYSTEM, cp.graph_user_message(self.case), GraphOut, config.CASE_EFFORT_MEDIUM)
            self.case.graph = build_graph(self.case, out)
            self.case.graph_status = "ready"
        except Exception as exc:  # noqa: BLE001
            logger.exception("graph for case %s failed", self.case.id)
            self.case.graph_status = "error"
            await self.emit("warning", message=f"The map could not be generated: {exc}")
        await self._changed_state()

    async def answer(self, question_id: str, choice: int, attempt: int = 1) -> QuizAnswer:
        """Attempt 1 is the scored first pass. Attempt 2 is the second try on a question missed the first time."""
        quiz = self.case.quiz
        if quiz is None or self.case.stage == "explore":
            raise CaseStateError("The quiz isn't open yet")
        question = next((q for q in quiz.questions if q.id == question_id), None)
        if question is None:
            raise CaseStateError("Unknown question or option")
        if attempt == 2:
            first = next((a for a in quiz.answers if a.question_id == question_id and a.attempt == 1), None)
            if first is None or first.correct:
                raise CaseStateError("Only missed questions get a second try")
            options, correct_index = question.second_try().options, question.second_try().correct_index
        else:
            options, correct_index = question.options, question.correct_index
        if not (0 <= choice < len(options)):
            raise CaseStateError("Unknown question or option")
        answer = QuizAnswer(question_id=question_id, choice=choice, correct=choice == correct_index, attempt=attempt)
        quiz.answers = [a for a in quiz.answers if not (a.question_id == question_id and a.attempt == attempt)] + [answer]
        await self._changed_state()
        return answer

    # ------------------------------------------------------------ guided flow

    async def advance(self) -> Case:
        """Move to the next step. Explore -> Learn needs the quiz; Learn -> Strategize needs every answer and the map."""
        case = self.case
        if case.stage == "explore":
            if case.status != "explored" or case.quiz is None:
                raise CaseStateError("Finish exploring first")
            case.stage = "learn"
        elif case.stage == "learn":
            assert case.quiz is not None
            answered = {a.question_id for a in case.quiz.answers if a.attempt == 1}
            if any(q.id not in answered for q in case.quiz.questions):
                raise CaseStateError("Answer every question first")
            if case.graph is None:
                raise CaseStateError("The map isn't ready yet")
            case.stage = "strategize"
        else:
            raise CaseStateError("This is the last step")
        await self._changed_state()
        return case

    # ---------------------------------------------------------- strategy tests

    def test_strategy(self, text: str) -> StrategyTest:
        self._require("explored")
        if self.case.stage != "strategize":
            raise CaseStateError("Finish the quiz first")
        if self.case.graph is None:
            raise CaseStateError("The map isn't ready yet")
        if any(t.status in ("matching", "simulating", "predicting") for t in self.case.strategy_tests):
            raise CaseStateError("Another strategy is still being tested")
        test = StrategyTest(id=f"t{len(self.case.strategy_tests) + 1}", text=text.strip())
        self.case.strategy_tests.append(test)
        self._spawn(self._guard_test(test))
        return test

    async def stop_strategy(self, test_id: str) -> None:
        test = next((t for t in self.case.strategy_tests if t.id == test_id), None)
        if test is None or test.status not in ("matching", "simulating", "predicting"):
            raise CaseStateError("That test isn't running")
        self._stop_tests.add(test_id)
        await self._stop_sims(test.experiment_ids)

    async def _guard_test(self, test: StrategyTest) -> None:
        try:
            await self._run_test(test)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("strategy test %s failed", test.id)
            test.status, test.error = "error", str(exc) or exc.__class__.__name__
            await self._changed_state()

    async def _run_test(self, test: StrategyTest) -> None:
        case = self.case
        stopped = lambda: test.id in self._stop_tests  # noqa: E731
        await self._changed_state()

        match = await self._call(
            "strategy", cp.MATCHER_SYSTEM, cp.matcher_user_message(case, test.text), MatchOut, config.CASE_EFFORT_MEDIUM
        )
        strategy = strategy_from_out(f"st{len(case.strategies) + 1}", match.strategy, source="user_test")
        case.strategies.append(strategy)
        test.strategy, test.match_rationale = strategy, match.rationale
        completed = {e.id for e in case.experiments if e.status == "complete"}
        if match.same_core_moves:
            test.reused_experiment_ids = [e for e in match.matching_experiment_ids if e in completed][: config.STRATEGY_MAX_SIMS]
        await self._changed_state()

        evidence = list(test.reused_experiment_ids)
        targets = [config.STRATEGY_EARLY_SIMS, config.STRATEGY_MAX_SIMS] if not evidence else [len(evidence)]
        for target in targets:
            # Attempted, not finished: a failed simulation is not retried past the cap.
            missing = target - len(test.reused_experiment_ids) - len(test.experiment_ids)
            if missing > 0 and not stopped():
                test.status = "simulating"
                batch = self._new_test_experiments(strategy.id, missing, offset=len(test.experiment_ids))
                case.experiments.extend(batch)
                test.experiment_ids.extend(e.id for e in batch)
                await self._changed_state()
                await self._run_experiments(batch, stop=stopped)
                evidence += [e.id for e in batch if e.status == "complete"]
            if not evidence:
                break
            if test.prediction is not None and stopped():
                break
            test.status = "predicting"
            await self._changed_state()
            out = await self._call(
                "strategy",
                cp.PREDICTOR_SYSTEM,
                cp.predictor_user_message(case, strategy, self._runs_for(evidence), evidence),
                PredictionOut,
                config.CASE_EFFORT_MEDIUM,
            )
            reached_last_target = target == targets[-1]
            early = len(evidence) < config.STRATEGY_EARLY_SIMS or not reached_last_target
            test.prediction = build_prediction(case, out, evidence, early_read=early)
            await self._changed_state()
            if stopped():
                break

        if test.prediction is None:
            test.status = "stopped" if stopped() else "error"
            test.error = None if stopped() else "None of the simulations finished."
        else:
            test.status = "done"
        await self._changed_state()

    def _new_test_experiments(self, strategy_id: str, count: int, *, offset: int) -> list[Experiment]:
        profiles = profiles_by_plausibility(self.case)
        start = len(self.case.experiments) + 1
        return [
            Experiment(
                id=f"e{start + i}",
                strategy_id=strategy_id,
                profile_id=profiles[(offset + i) % len(profiles)].id,
                opening="user" if (offset + i) % 2 == 0 else "counterpart",
            )
            for i in range(count)
        ]

    def busy(self) -> bool:
        """True while any task may still write to this case."""
        return (
            self.case.status in BUSY_STATUSES
            or bool(self._side_tasks)
            or (self.task is not None and not self.task.done())
            or self._brief_in_flight
            or "working" in (self.case.quiz_status, self.case.graph_status)
        )

    async def shutdown(self) -> None:
        tasks = [t for t in [self.task, *self._side_tasks] if t and not t.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class CaseRegistry:
    """Live case controllers, loaded from the JSON store on demand."""

    def __init__(self, llm_factory: Callable[[], LLM], store: CaseStore, runs: RunRegistry) -> None:
        self._llm_factory = llm_factory
        self.store = store
        self.runs = runs
        self.live: dict[str, CaseController] = {}

    def create(self, documents: list[CaseDocument], skipped: list[str]) -> CaseController:
        case = Case(id=uuid.uuid4().hex[:12], documents=documents, skipped_files=skipped)
        controller = CaseController(case, self._llm_factory(), self.store, self.runs)
        self.live[case.id] = controller
        self.store.save(case)
        controller.start_analysis()
        return controller

    def controller(self, case_id: str) -> CaseController | None:
        if case_id in self.live:
            return self.live[case_id]
        case = self.store.load(case_id)
        if case is None:
            return None
        _recover(case)
        controller = CaseController(case, self._llm_factory(), self.store, self.runs)
        self.live[case_id] = controller
        return controller

    def delete(self, case_id: str) -> bool:
        controller = self.live.get(case_id)
        if controller and controller.busy():
            raise CaseStateError("Stop the work in progress before deleting this case")
        self.live.pop(case_id, None)
        case = controller.case if controller else self.store.load(case_id)
        if case is None:
            return False
        for exp in case.experiments:
            if exp.run_id:
                self.runs.live.pop(exp.run_id, None)
                self.runs.store.delete(exp.run_id)
        return self.store.delete(case_id)

    async def shutdown(self) -> None:
        await asyncio.gather(*(c.shutdown() for c in self.live.values()))


def _recover(case: Case) -> None:
    """A case loaded from disk with work marked in progress was interrupted by a restart."""
    interrupted = "The server restarted while this was in progress."
    if case.status in BUSY_STATUSES:
        case.status, case.error = "error", case.error or interrupted
    for exp in case.experiments:
        if exp.status in ("queued", "running"):
            exp.status, exp.error = "error", interrupted
    for test in case.strategy_tests:
        if test.status in ("matching", "simulating", "predicting"):
            test.status, test.error = "error", interrupted
    if case.quiz_status == "working":
        case.quiz_status = "error"
    if case.graph_status == "working":
        case.graph_status = "error"

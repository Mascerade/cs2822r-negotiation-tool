from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from app import config
from app.case_engine import _recover
from app.case_schemas import Case, Experiment
from app.case_store import CaseStore
from app.main import create_app
from app.storage import RunStore

from .fakes import FakeLLM, ScriptedTurn

BRIEF = "You are an officer of the Border Authority. Your task is to register everyone within two weeks."
NEWS = "The town council met on Monday to discuss the arrivals and the state of the clinic."


@dataclass
class Factory:
    """Builds a fresh FakeLLM per run (and per case), tracking how many turns run at once."""

    gate: asyncio.Event | None = None
    # Plain flags the fake polls; unlike an asyncio.Event they are safe to flip from the test thread.
    hold_turns: bool = False
    hold_types: set[type] = field(default_factory=set)
    fail_runs: set[int] = field(default_factory=set)
    count: int = 0
    active: int = 0
    max_active: int = 0

    def __call__(self) -> FakeLLM:
        self.count += 1
        index, factory = self.count, self

        class Tracking(FakeLLM):
            async def negotiator_turn(self, system, messages, on_text):
                factory.active += 1
                factory.max_active = max(factory.max_active, factory.active)
                try:
                    if index in factory.fail_runs:
                        raise RuntimeError("simulated API failure")
                    if factory.gate is not None:
                        await factory.gate.wait()
                    while factory.hold_turns:
                        await asyncio.sleep(0.01)
                    await asyncio.sleep(0.005)
                    return await super().negotiator_turn(system, messages, on_text)
                finally:
                    factory.active -= 1

            async def structured(self, system, user_message, output_format, **kwargs):
                while output_format in factory.hold_types:
                    await asyncio.sleep(0.01)
                return await super().structured(system, user_message, output_format, **kwargs)

        return Tracking(
            script=[
                ScriptedTurn("Let's talk."),
                ScriptedTurn("Here are terms.", action="propose_final_deal", terms="Register in place"),
                ScriptedTurn("Agreed.", action="accept_deal"),
            ]
        )


@pytest.fixture
def factory():
    return Factory()


@pytest.fixture
def client(tmp_path, factory):
    app = create_app(llm_factory=factory, store=RunStore(tmp_path), case_store=CaseStore(tmp_path))
    with TestClient(app) as c:
        yield c


def _upload(client, files=None):
    files = files or [
        ("files", ("Rolecard.txt", BRIEF.encode(), "text/plain")),
        ("files", ("News.txt", NEWS.encode(), "text/plain")),
        ("files", ("photo.png", b"\x89PNG", "image/png")),
        ("files", (".DS_Store", b"junk", "application/octet-stream")),
    ]
    return client.post("/api/cases", files=files)


def _wait(client, case_id, predicate, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        case = client.get(f"/api/cases/{case_id}").json()
        if predicate(case):
            return case
        time.sleep(0.02)
    raise AssertionError(f"timed out; last status {case['status']}")


def _ready_case(client):
    created = _upload(client).json()
    return _wait(client, created["id"], lambda c: c["status"] == "ready")


def _explored_case(client, n_sims=4):
    case = _ready_case(client)
    assert client.post(f"/api/cases/{case['id']}/explore", json={"n_sims": n_sims, "max_rounds": 3}).status_code == 200
    return _wait(client, case["id"], lambda c: c["status"] == "explored" and c["quiz_status"] == "ready" and c["graph_status"] == "ready")


def _learning_case(client, n_sims=4):
    case = _explored_case(client, n_sims)
    assert client.post(f"/api/cases/{case['id']}/advance").json()["stage"] == "learn"
    return client.get(f"/api/cases/{case['id']}").json()


def _strategizing_case(client, n_sims=4):
    case = _learning_case(client, n_sims)
    for q in case["quiz"]["questions"]:
        client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": q["id"], "choice": 0})
    assert client.post(f"/api/cases/{case['id']}/advance").json()["stage"] == "strategize"
    return client.get(f"/api/cases/{case['id']}").json()


# ---------------------------------------------------------------- analysis


def test_upload_analyzes_and_reports_skipped_files(client):
    case = _ready_case(client)
    assert [d["filename"] for d in case["documents"]] == ["Rolecard.txt", "News.txt"]
    assert case["skipped_files"] == ["photo.png (unsupported type)"]
    assert case["user_side"] == "p1"
    assert case["model"]["parties"][0]["name"] == "Officer of the Border Authority"
    assert case["documents"][0]["owner"] == "p1"
    assert case["documents"][1]["owner"] == "shared"
    verified = {f["statement"]: f["citations"][0]["verified"] for f in case["model"]["facts"]}
    assert any(verified.values())
    assert not verified["A claim whose quote is in no document"]


def test_upload_with_nothing_readable_is_rejected(client):
    response = _upload(client, files=[("files", ("photo.png", b"\x89PNG", "image/png"))])
    assert response.status_code == 400


def test_switching_side(client):
    case = _ready_case(client)
    switched = client.post(f"/api/cases/{case['id']}/side", json={"side": "p2"}).json()
    assert switched["user_side"] == "p2"


def test_brief_chat(client):
    case = _ready_case(client)
    messages = client.post(f"/api/cases/{case['id']}/brief", json={"text": "Try registering people in place."}).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]


def test_estimate(client):
    case = _ready_case(client)
    estimate = client.get(f"/api/cases/{case['id']}/estimate?n_sims=8&max_rounds=6").json()
    assert estimate["explore_usd"] > 0 and estimate["strategy_usd"] > 0


# ------------------------------------------------------------- exploration


def test_explore_runs_simulations_and_builds_everything(client):
    case = _explored_case(client)
    assert len(case["experiments"]) == 4
    assert all(e["status"] == "complete" for e in case["experiments"])
    assert all(e["outcome"]["end_reason"] == "agreement" for e in case["experiments"])
    run = client.get(f"/api/runs/{case['experiments'][0]['run_id']}").json()
    assert run["case_id"] == case["id"]
    assert run["analysis"] is None  # the per-run observer is skipped
    assert run["debriefs"]
    insights = case["synthesis"]["insights"]
    assert insights and all(i["confidence"]["band"] in ("low", "medium", "high", "flagged") for i in insights)
    assert case["quiz"]["questions"]
    assert {n["kind"] for n in case["graph"]["nodes"]} == {"principal", "batna", "stakeholder", "issue"}
    assert case["sim_costs_usd"] > 0


def test_simulations_respect_the_concurrency_limit(client, factory, monkeypatch):
    monkeypatch.setattr(config, "SIM_CONCURRENCY", 2)
    _explored_case(client, n_sims=6)
    assert factory.max_active <= 2


def test_one_failing_simulation_does_not_sink_the_batch(client, factory):
    # Instance 1 is the case's own LLM; instances 2.. are runs.
    factory.fail_runs = {3}
    case = _explored_case(client)
    statuses = sorted(e["status"] for e in case["experiments"])
    assert statuses == ["complete", "complete", "complete", "error"]
    assert case["synthesis"] is not None


def test_stopping_exploration_with_nothing_finished_returns_to_ready(client, factory):
    factory.gate = asyncio.Event()  # never set: every turn blocks
    case = _ready_case(client)
    client.post(f"/api/cases/{case['id']}/explore", json={"n_sims": 4, "max_rounds": 3})
    _wait(client, case["id"], lambda c: c["status"] == "simulating" and any(e["status"] == "running" for e in c["experiments"]))
    assert client.post(f"/api/cases/{case['id']}/explore/stop").status_code == 200
    stopped = _wait(client, case["id"], lambda c: c["status"] == "ready")
    assert stopped["experiments"] == []


def test_explore_twice_is_a_conflict(client):
    case = _explored_case(client)
    assert client.post(f"/api/cases/{case['id']}/explore", json={"n_sims": 4, "max_rounds": 3}).status_code == 409


# ---------------------------------------------------------------- learning


def test_quiz_answers_are_recorded_and_replaced(client):
    case = _learning_case(client)
    question = case["quiz"]["questions"][0]
    wrong = 1 - question["correct_index"] if question["kind"] == "true_false" else (question["correct_index"] + 1) % len(question["options"])
    assert client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": question["id"], "choice": wrong}).json()["correct"] is False
    client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": question["id"], "choice": question["correct_index"]})
    answers = client.get(f"/api/cases/{case['id']}").json()["quiz"]["answers"]
    assert len(answers) == 1 and answers[0]["correct"] is True


def _wrong(question):
    return (question["correct_index"] + 1) % len(question["options"])


def test_second_try_only_for_missed_questions_and_kept_apart(client):
    case = _learning_case(client)
    url = f"/api/cases/{case['id']}/quiz/answers"
    missed, right = case["quiz"]["questions"][:2]
    client.post(url, json={"question_id": missed["id"], "choice": _wrong(missed)})
    client.post(url, json={"question_id": right["id"], "choice": right["correct_index"]})

    assert client.post(url, json={"question_id": right["id"], "choice": 0, "attempt": 2}).status_code == 409
    retry = missed["retry"]
    second = client.post(url, json={"question_id": missed["id"], "choice": retry["correct_index"], "attempt": 2}).json()
    assert second["correct"] is True and second["attempt"] == 2

    answers = client.get(f"/api/cases/{case['id']}").json()["quiz"]["answers"]
    first = next(a for a in answers if a["question_id"] == missed["id"] and a["attempt"] == 1)
    assert first["correct"] is False  # the first-pass score stays what it was
    assert len(answers) == 3


def test_second_tries_do_not_count_toward_moving_on(client):
    case = _learning_case(client)
    url = f"/api/cases/{case['id']}/quiz/answers"
    q1 = case["quiz"]["questions"][0]
    client.post(url, json={"question_id": q1["id"], "choice": _wrong(q1)})
    client.post(url, json={"question_id": q1["id"], "choice": 0, "attempt": 2})
    assert client.post(f"/api/cases/{case['id']}/advance").status_code == 409


def test_bad_answer_is_rejected(client):
    case = _learning_case(client)
    response = client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": "q1", "choice": 9})
    assert response.status_code == 409


# ---------------------------------------------------------- strategy tests


def _wait_test(client, case_id, test_id):
    return _wait(client, case_id, lambda c: next(t for t in c["strategy_tests"] if t["id"] == test_id)["status"] in ("done", "stopped", "error"))


def test_novel_strategy_runs_three_then_six(client):
    case = _strategizing_case(client)
    test = client.post(f"/api/cases/{case['id']}/strategies", json={"text": "Offer to fund local shelters"}).json()
    final = _wait_test(client, case["id"], test["id"])
    result = next(t for t in final["strategy_tests"] if t["id"] == test["id"])
    assert result["status"] == "done"
    assert len(result["experiment_ids"]) == config.STRATEGY_MAX_SIMS
    assert result["reused_experiment_ids"] == []
    assert result["prediction"]["confidence"]["early_read"] is False
    assert result["prediction"]["after"]["nodes"]


def test_matching_strategy_reuses_simulations(client):
    case = _strategizing_case(client)
    before = len(case["experiments"])
    test = client.post(f"/api/cases/{case['id']}/strategies", json={"text": "reuse what already worked"}).json()
    final = _wait_test(client, case["id"], test["id"])
    result = next(t for t in final["strategy_tests"] if t["id"] == test["id"])
    assert result["reused_experiment_ids"] == ["e1"]
    assert result["experiment_ids"] == []
    assert len(final["experiments"]) == before


def test_stopping_a_strategy_before_any_result(client, factory):
    case = _strategizing_case(client)
    factory.gate = asyncio.Event()
    test = client.post(f"/api/cases/{case['id']}/strategies", json={"text": "Something new"}).json()
    _wait(client, case["id"], lambda c: c["strategy_tests"][-1]["status"] == "simulating")
    assert client.post(f"/api/cases/{case['id']}/strategies/{test['id']}/stop").status_code == 200
    final = _wait_test(client, case["id"], test["id"])
    assert final["strategy_tests"][-1]["status"] == "stopped"


def test_strategy_needs_an_explored_case(client):
    case = _ready_case(client)
    assert client.post(f"/api/cases/{case['id']}/strategies", json={"text": "Anything"}).status_code == 409


# ----------------------------------------------------------- housekeeping


def test_delete_removes_case_and_its_runs(client):
    case = _explored_case(client)
    run_id = case["experiments"][0]["run_id"]
    assert client.delete(f"/api/cases/{case['id']}").status_code == 204
    assert client.get(f"/api/cases/{case['id']}").status_code == 404
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_list_cases(client):
    case = _ready_case(client)
    items = client.get("/api/cases").json()
    assert items[0]["id"] == case["id"]
    assert items[0]["user_name"] == "Officer of the Border Authority"


def test_recover_marks_interrupted_work():
    case = Case(id="abc123", status="simulating", experiments=[Experiment(id="e1", strategy_id="st1", profile_id="c1", status="running")])
    case.quiz_status = "working"
    _recover(case)
    assert case.status == "error"
    assert case.experiments[0].status == "error"
    assert case.quiz_status == "error"


def test_retry_after_a_failed_analysis(tmp_path):
    factory = Factory()
    calls = {"n": 0}

    def flaky_analyst(system, user):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("gateway hiccup")
        from app import demo_case

        return demo_case.analyst(system, user)

    from app.case_schemas import AnalystOut

    def make():
        llm = factory()
        llm.overrides[AnalystOut] = flaky_analyst
        return llm

    app = create_app(llm_factory=make, store=RunStore(tmp_path), case_store=CaseStore(tmp_path))
    with TestClient(app) as client:
        created = _upload(client).json()
        failed = _wait(client, created["id"], lambda c: c["status"] == "error")
        assert "gateway hiccup" in failed["error"]
        assert client.post(f"/api/cases/{created['id']}/retry").status_code == 200
        _wait(client, created["id"], lambda c: c["status"] == "ready")


# ---------------------------------------------------------- review fixes


def test_estimate_rejects_out_of_range_settings(client):
    case = _ready_case(client)
    assert client.get(f"/api/cases/{case['id']}/estimate?n_sims=100").status_code == 422


def test_a_simulation_stopped_by_hand_is_not_evidence(client, factory):
    factory.hold_turns = True
    case = _ready_case(client)
    client.post(f"/api/cases/{case['id']}/explore", json={"n_sims": 4, "max_rounds": 3})
    running = _wait(client, case["id"], lambda c: any(e["status"] == "running" and e["run_id"] for e in c["experiments"]))
    target = next(e for e in running["experiments"] if e["status"] == "running" and e["run_id"])
    assert client.post(f"/api/runs/{target['run_id']}/stop").status_code == 200
    factory.hold_turns = False
    done = _wait(client, case["id"], lambda c: c["status"] == "explored")
    stopped = next(e for e in done["experiments"] if e["id"] == target["id"])
    assert stopped["status"] == "stopped"
    assert all(target["id"] not in i["supporting"] for i in done["synthesis"]["insights"])


def test_delete_waits_for_quiz_and_map(client, factory):
    from app.case_schemas import QuizOut

    factory.hold_types = {QuizOut}
    case = _ready_case(client)
    client.post(f"/api/cases/{case['id']}/explore", json={"n_sims": 2, "max_rounds": 3})
    _wait(client, case["id"], lambda c: c["status"] == "explored" and c["quiz_status"] == "working")
    assert client.delete(f"/api/cases/{case['id']}").status_code == 409
    factory.hold_types = set()
    _wait(client, case["id"], lambda c: c["quiz_status"] == "ready")
    assert client.delete(f"/api/cases/{case['id']}").status_code == 204


def test_failed_simulations_do_not_push_a_strategy_past_the_cap(client, factory):
    case = _strategizing_case(client)  # LLM instances 1-5: the case plus four runs
    factory.fail_runs = {6}  # the first simulation of the strategy test
    test = client.post(f"/api/cases/{case['id']}/strategies", json={"text": "Something new"}).json()
    final = _wait_test(client, case["id"], test["id"])
    result = next(t for t in final["strategy_tests"] if t["id"] == test["id"])
    assert len(result["experiment_ids"]) == config.STRATEGY_MAX_SIMS
    assert result["prediction"]["total"] == config.STRATEGY_MAX_SIMS - 1
    assert result["prediction"]["confidence"]["early_read"] is False


def test_a_failed_brief_records_nothing(tmp_path):
    from app.case_schemas import BriefReplyOut

    factory = Factory()

    def make():
        llm = factory()
        llm.overrides[BriefReplyOut] = lambda system, user: (_ for _ in ()).throw(RuntimeError("gateway hiccup"))
        return llm

    app = create_app(llm_factory=make, store=RunStore(tmp_path), case_store=CaseStore(tmp_path))
    with TestClient(app) as client:
        case = _ready_case(client)
        response = client.post(f"/api/cases/{case['id']}/brief", json={"text": "An idea"})
        assert response.status_code == 502
        assert client.get(f"/api/cases/{case['id']}").json()["brief"] == []


# ------------------------------------------------------------- guided flow


def test_the_flow_only_moves_forward_when_each_step_is_done(client):
    case = _ready_case(client)
    assert client.post(f"/api/cases/{case['id']}/advance").status_code == 409  # not explored yet
    case = _explored_case(client)
    assert case["stage"] == "explore"
    q = case["quiz"]["questions"][0]
    assert client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": q["id"], "choice": 0}).status_code == 409
    assert client.post(f"/api/cases/{case['id']}/advance").json()["stage"] == "learn"
    assert client.post(f"/api/cases/{case['id']}/strategies", json={"text": "Anything"}).status_code == 409
    assert client.post(f"/api/cases/{case['id']}/advance").status_code == 409  # quiz unanswered
    for q in case["quiz"]["questions"]:
        client.post(f"/api/cases/{case['id']}/quiz/answers", json={"question_id": q["id"], "choice": 0})
    assert client.post(f"/api/cases/{case['id']}/advance").json()["stage"] == "strategize"
    assert client.post(f"/api/cases/{case['id']}/advance").status_code == 409  # last step


def test_retrying_failed_simulations_completes_the_batch(client, factory):
    factory.fail_runs = {3, 4}  # two of the four explore runs (instance 1 is the case)
    case = _explored_case(client)
    assert sorted(e["status"] for e in case["experiments"]) == ["complete", "complete", "error", "error"]
    assert client.post(f"/api/cases/{case['id']}/explore/retry-failed").status_code == 200
    done = _wait(client, case["id"], lambda c: c["status"] == "explored" and c["quiz_status"] == "ready" and c["graph_status"] == "ready")
    assert all(e["status"] == "complete" for e in done["experiments"])
    assert client.post(f"/api/cases/{case['id']}/explore/retry-failed").status_code == 409  # nothing left to retry

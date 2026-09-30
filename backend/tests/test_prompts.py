from __future__ import annotations

from app import prompts
from app.schemas import NegotiationAction, SetupDocument, TranscriptEntry


def _msg(role, round_, text, action=None):
    return TranscriptEntry(kind="message", role=role, round=round_, text=text, action=action)


def test_documents_respect_visibility(setup_factory):
    setup = setup_factory()
    a_titles = [d.title for d in prompts.collect_documents(setup, "a")]
    b_titles = [d.title for d in prompts.collect_documents(setup, "b")]
    all_titles = [d.title for d in prompts.collect_documents(setup, None)]
    assert a_titles == ["Rolecard.docx", "News.docx"]
    assert b_titles == ["News.docx"]
    assert all_titles == ["Rolecard.docx", "News.docx"]


def test_identical_private_copies_become_shared(setup_factory):
    setup = setup_factory(
        documents=[
            SetupDocument(id="1", filename="News A.docx", text="Same public article", visibility="a"),
            SetupDocument(id="2", filename="News B.docx", text="Same public article", visibility="b"),
        ]
    )
    docs_b = prompts.collect_documents(setup, "b")
    assert len(docs_b) == 1 and docs_b[0].visibility_label.startswith("Shared")


def test_system_prompt_flags_missing_red_lines_and_private_docs(setup_factory):
    setup = setup_factory()
    b_system = prompts.negotiator_system(setup, "b")
    assert "not given to you" in b_system  # red lines absent -> infer
    assert "no private briefing documents" in b_system
    assert "FWB private brief" not in b_system
    a_system = prompts.negotiator_system(setup, "a")
    assert "No militia hires" in a_system
    assert "no private briefing documents" not in a_system


def test_messages_alternate_and_start_with_user(setup_factory):
    setup = setup_factory()
    transcript = [_msg("a", 1, "Hello from FWB"), _msg("b", 1, "Commander replies"), _msg("a", 2, "FWB again")]
    msgs_b = prompts.negotiator_messages(setup, transcript, "b", next_round=2)
    assert [m["role"] for m in msgs_b] == ["user", "assistant", "user"]
    assert "FWB: Hello from FWB" in msgs_b[0]["content"][1]["text"]
    assert "Round 2 of 3" in msgs_b[-1]["content"][-1]["text"]
    assert "final round" not in msgs_b[-1]["content"][-1]["text"]


def test_message_prefix_is_stable_between_turns(setup_factory):
    """Turn N+1's messages must extend turn N's exactly (prompt caching)."""
    setup = setup_factory()
    t = [_msg("a", 1, "one"), _msg("b", 1, "two")]
    before = prompts.negotiator_messages(setup, t, "a", next_round=2)
    t += [_msg("a", 2, "three"), _msg("b", 2, "four")]
    after = prompts.negotiator_messages(setup, t, "a", next_round=3)
    assert after[: len(before)] == before
    assert "final round" in after[-1]["content"][-1]["text"]


def test_own_action_replayed_as_tool_use_with_result(setup_factory):
    setup = setup_factory()
    proposal = NegotiationAction(type="propose_final_deal", deal_terms="200 local hires", tool_use_id="toolu_1")
    t = [_msg("a", 1, "Here is our offer.", proposal), _msg("b", 1, "Let me think.")]
    msgs_a = prompts.negotiator_messages(setup, t, "a", next_round=2)
    assistant = msgs_a[1]["content"]
    assert assistant[-1]["type"] == "tool_use" and assistant[-1]["input"]["deal_terms"] == "200 local hires"
    assert msgs_a[2]["content"][0] == {
        "type": "tool_result",
        "tool_use_id": "toolu_1",
        "content": "Recorded. Your final terms have been formally tabled to Camp Commander.",
    }
    msgs_b = prompts.negotiator_messages(setup, t[:1], "b", next_round=1)
    assert "formally tabled final terms: 200 local hires" in msgs_b[0]["content"][1]["text"]


def test_coach_notes_only_reach_their_target(setup_factory):
    setup = setup_factory()
    t = [
        _msg("a", 1, "one"),
        _msg("b", 1, "two"),
        TranscriptEntry(kind="coach_note", role="a", round=1, text="Push on storage"),
    ]
    a_text = str(prompts.negotiator_messages(setup, t, "a", next_round=2))
    b_text = str(prompts.negotiator_messages(setup, t, "b", next_round=2))
    assert "Push on storage" in a_text
    assert "Push on storage" not in b_text


def test_observer_prompt_includes_everything(setup_factory):
    setup = setup_factory()
    t = [_msg("a", 1, "one"), TranscriptEntry(kind="coach_note", role="b", round=1, text="Stall"), _msg("b", 1, "two")]
    text = prompts.observer_user_message(setup, t, {}, "max_rounds", None)
    assert "FWB private brief" in text and "Public news" in text
    assert "ROLE OF INTEREST" in text
    assert "NOT PROVIDED" in text  # Camp Commander's missing fields are flagged
    assert "played from shared information only" in text
    assert "coach note to Camp Commander" in text
    assert "T1 (round 1), FWB: one" in text and "T2 (round 1), Camp Commander: two" in text


def test_own_thinking_is_replayed_before_tool_use(setup_factory):
    setup = setup_factory()
    thinking = [{"type": "thinking", "thinking": "They need a win.", "signature": "sig"}]
    action = NegotiationAction(type="walk_away", tool_use_id="toolu_9")
    t = [TranscriptEntry(kind="message", role="a", round=1, text="Goodbye.", action=action, thinking=thinking)]
    assistant = prompts.negotiator_messages(setup, t, "a", next_round=None)[1]["content"]
    assert [b["type"] for b in assistant] == ["thinking", "text", "tool_use"]
    b_view = str(prompts.negotiator_messages(setup, t, "b", next_round=1))
    assert "They need a win." not in b_view

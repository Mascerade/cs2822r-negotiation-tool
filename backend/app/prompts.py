"""Prompt construction for negotiators, debriefs, and the observer.

Everything here is deterministic given the run state: a negotiator's message list
for turn N+1 is always an exact extension of the list for turn N, which keeps the
prompt-cache prefix intact across turns.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .schemas import (
    EndReason,
    NegotiationAction,
    NegotiatorDebrief,
    RoleKey,
    RunSetup,
    TranscriptEntry,
    other_role,
)

ACTION_TOOL_NAME = "negotiation_action"

NEGOTIATION_ACTION_TOOL: dict[str, Any] = {
    "name": ACTION_TOOL_NAME,
    "description": (
        "Record a formal move at the table. Use it only for formal moves; ordinary discussion, offers "
        "being floated, and questions need no tool. "
        "propose_final_deal: table complete final terms you are ready to sign (put them in deal_terms). "
        "accept_deal: accept the counterpart's formal proposal currently on the table. "
        "reject_deal: formally reject the counterpart's proposal on the table. "
        "walk_away: end the negotiation without agreement because continuing is worse than your alternative."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["propose_final_deal", "accept_deal", "reject_deal", "walk_away"],
            },
            "deal_terms": {
                "type": "string",
                "description": "For propose_final_deal: the complete terms. Otherwise an empty string.",
            },
        },
        "required": ["action", "deal_terms"],
        "additionalProperties": False,
    },
}

END_REASON_TEXT: dict[EndReason, str] = {
    "agreement": "both sides reached a formal agreement",
    "walk_away": "one side walked away from the table",
    "max_rounds": "the session ran out of time (maximum rounds reached) without a formal agreement",
    "stopped": "the facilitator stopped the session early",
    "error": "the session was interrupted by a technical error",
}


@dataclass(frozen=True)
class VisibleDoc:
    title: str
    text: str
    visibility_label: str


def _visibility_label(setup: RunSetup, visibility: str) -> str:
    if visibility == "shared":
        return "Shared (both sides have it)"
    return f"Private to {setup.roles[visibility].name}"  # type: ignore[index]


def collect_documents(setup: RunSetup, viewer: RoleKey | None) -> list[VisibleDoc]:
    """Documents visible to `viewer` (None = the observer, who sees everything).

    Identical texts are included once, keeping the broadest visibility.
    """
    raw: list[tuple[str, str, str]] = []  # (title, text, visibility)
    if setup.shared_context.strip():
        raw.append(("Shared context (entered by the user)", setup.shared_context.strip(), "shared"))
    for doc in setup.documents:
        raw.append((doc.filename, doc.text, doc.visibility))
    for role in ("a", "b"):
        ctx = setup.private_context.get(role, "").strip()  # type: ignore[call-overload]
        if ctx:
            raw.append((f"Private notes for {setup.roles[role].name} (entered by the user)", ctx, role))  # type: ignore[index]

    by_hash: dict[str, list[Any]] = {}
    order: list[str] = []
    for title, text, visibility in raw:
        if not text.strip():
            continue
        digest = hashlib.sha256(text.strip().encode()).hexdigest()
        if digest in by_hash:
            existing = by_hash[digest]
            if existing[2] != visibility:
                existing[2] = "shared"  # Same text given to both sides = effectively shared.
            continue
        by_hash[digest] = [title, text, visibility]
        order.append(digest)

    docs: list[VisibleDoc] = []
    for digest in order:
        title, text, visibility = by_hash[digest]
        if viewer is None or visibility in ("shared", viewer):
            docs.append(VisibleDoc(title=title, text=text.strip(), visibility_label=_visibility_label(setup, visibility)))
    return docs


def has_private_material(setup: RunSetup, role: RoleKey) -> bool:
    return any(d.visibility_label.startswith("Private") for d in collect_documents(setup, role))


def _render_documents(docs: list[VisibleDoc]) -> str:
    if not docs:
        return "<documents>\n(No case documents were provided.)\n</documents>"
    parts = [
        f'<document index="{i}" title="{d.title}" access="{d.visibility_label}">\n{d.text}\n</document>'
        for i, d in enumerate(docs, start=1)
    ]
    return "<documents>\n" + "\n\n".join(parts) + "\n</documents>"


# ---------------------------------------------------------------------------
# Negotiator
# ---------------------------------------------------------------------------


def negotiator_system(setup: RunSetup, viewer: RoleKey) -> str:
    me = setup.roles[viewer]
    them = setup.roles[other_role(viewer)]

    card = [f"Name: {me.name}"]
    if me.description.strip():
        card.append(f"Who you are: {me.description.strip()}")
    card.append(
        f"Your goals and priorities: {me.goals.strip()}"
        if me.goals.strip()
        else "Your goals and priorities: not spelled out. Work them out from your documents and your role."
    )
    card.append(
        f"Your red lines and walk-away alternative (BATNA): {me.red_lines.strip()}"
        if me.red_lines.strip()
        else "Your red lines and walk-away alternative (BATNA): not given to you. Before you speak, decide on "
        "realistic red lines and a walk-away alternative based on your documents and role, keep them private, "
        "and hold them consistently. You will be asked about them after the session."
    )
    if me.style.strip():
        card.append(f"Negotiating style: {me.style.strip()}")

    counterpart = f"Name: {them.name}"
    if them.description.strip():
        counterpart += f"\nWho they are: {them.description.strip()}"

    private_note = (
        ""
        if has_private_material(setup, viewer)
        else "\nYou have no private briefing documents, only shared/public information. Work from that; "
        "do not invent insider facts."
    )

    return f"""You are {me.name} in a live, realistic negotiation with {them.name}. This is a practice simulation, but play it for real: another AI plays {them.name}, and a neutral observer will study the session afterwards.

<your_role>
{chr(10).join(card)}
</your_role>

<counterpart>
{counterpart}
</counterpart>

<rules_of_play>
- Speak in the first person as {me.name}, as you would across the table: usually one to three short paragraphs. No stage directions, headings, or narration. Use a short list only when reading out terms.
- Pursue your side's interests. Do not concede without getting something in return, and do not agree just to be agreeable.
- Know when to close. If terms on the table meet your goals and beat your walk-away alternative, secure them: accept formally rather than stalling for extras, because a good deal left open can be lost. If you are near a workable deal, table complete final terms yourself. As the final round approaches, either table your best final terms or walk away.
- Ground what you say in your documents and your role. You may bluff or withhold information when that is strategically sensible, but do not invent facts that contradict your documents. You do not know what is in the other side's private documents.
- Messages from {them.name} arrive prefixed with their name. Bracketed lines are facilitator notices, not spoken words.
- A bracketed "Private note from your advisor" is visible only to you. Weigh it seriously and act on it if it serves your side, but never mention the note or the advisor aloud.
- Formal moves (tabling final terms, accepting, rejecting, walking away) happen only through the {ACTION_TOOL_NAME} tool; saying them aloud does not count, and a deal is only closed when someone calls accept_deal. Say your words first as normal text, then call the tool in the same turn. Ordinary discussion turns need no tool.
- When {them.name} has formally tabled final terms, answer them formally in that turn: accept_deal if they work for you, otherwise reject_deal or table your own counter with propose_final_deal.
- The session has at most {setup.max_rounds} rounds. Round notices tell you where you are.{private_note}
</rules_of_play>

Your case documents follow. They are everything you know about this situation.

{_render_documents(collect_documents(setup, viewer))}"""


def _round_notice(round_no: int, max_rounds: int) -> str:
    final = " This is the final round." if round_no == max_rounds else ""
    return f"[Round {round_no} of {max_rounds}. Your turn to speak.{final}]"


def _counterpart_action_notice(action: NegotiationAction, name: str) -> str:
    if not action.valid:
        return ""
    if action.type == "propose_final_deal":
        return (
            f"[{name} has formally tabled final terms: {action.deal_terms.strip()}. Answer formally this turn "
            "with the tool: accept_deal if these terms work for you, otherwise reject_deal or counter with "
            "propose_final_deal.]"
        )
    if action.type == "accept_deal":
        return f"[{name} has formally accepted your proposal.]"
    if action.type == "reject_deal":
        return f"[{name} has formally rejected your proposal. It is off the table.]"
    return f"[{name} has walked away from the table.]"


def _own_action_result(action: NegotiationAction, other_name: str) -> str:
    if not action.valid:
        if action.type == "accept_deal":
            return f"Not recorded: {other_name} has no formal proposal on the table to accept."
        return f"Not recorded: there is no proposal from {other_name} on the table to reject."
    return {
        "propose_final_deal": f"Recorded. Your final terms have been formally tabled to {other_name}.",
        "accept_deal": "Recorded. You have accepted the proposal; the negotiation concludes with an agreement.",
        "reject_deal": f"Recorded. {other_name}'s proposal has been formally rejected.",
        "walk_away": "Recorded. You have walked away from the table.",
    }[action.type]


def negotiator_messages(
    setup: RunSetup,
    transcript: list[TranscriptEntry],
    viewer: RoleKey,
    *,
    next_round: int | None,
    closing_note: str | None = None,
) -> list[dict[str, Any]]:
    """The conversation from `viewer`'s point of view.

    Own messages are assistant turns; everything else they can perceive (the
    counterpart's words, notices, their private coach notes) is folded into user turns.
    """
    them = setup.roles[other_role(viewer)]
    opener = setup.roles[setup.opening_role].name
    kickoff = (
        f"[The session is beginning. You are at the table with {them.name}. "
        f"{'You open.' if setup.opening_role == viewer else f'{opener} opens.'}]"
    )

    messages: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = [{"type": "text", "text": kickoff}]

    for entry in transcript:
        if entry.kind == "coach_note":
            if entry.role == viewer:
                pending.append(
                    {
                        "type": "text",
                        "text": f"[Private note from your advisor ({them.name} cannot see this): {entry.text.strip()}]",
                    }
                )
            continue

        if entry.role == viewer:
            pending.append({"type": "text", "text": _round_notice(entry.round, setup.max_rounds)})
            messages.append({"role": "user", "content": pending})
            content: list[dict[str, Any]] = [dict(b) for b in entry.thinking]
            if entry.text.strip():
                content.append({"type": "text", "text": entry.text.strip()})
            if entry.action:
                content.append(
                    {
                        "type": "tool_use",
                        "id": entry.action.tool_use_id,
                        "name": ACTION_TOOL_NAME,
                        "input": {"action": entry.action.type, "deal_terms": entry.action.deal_terms},
                    }
                )
            if not any(b["type"] in ("text", "tool_use") for b in content):
                content.append({"type": "text", "text": "(says nothing)"})
            messages.append({"role": "assistant", "content": content})
            pending = []
            if entry.action:
                pending.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": entry.action.tool_use_id,
                        "content": _own_action_result(entry.action, them.name),
                    }
                )
        else:
            spoken = f"{them.name}: {entry.text.strip()}" if entry.text.strip() else f"{them.name}: (says nothing)"
            if entry.action:
                notice = _counterpart_action_notice(entry.action, them.name)
                if notice:
                    spoken += f"\n\n{notice}"
            pending.append({"type": "text", "text": spoken})

    if next_round is not None:
        pending.append({"type": "text", "text": _round_notice(next_round, setup.max_rounds)})
    if closing_note:
        pending.append({"type": "text", "text": closing_note})
    if pending:
        messages.append({"role": "user", "content": pending})
    return messages


def debrief_request(setup: RunSetup, end_reason: EndReason, agreement_terms: str | None) -> str:
    outcome = END_REASON_TEXT[end_reason]
    agreed = f" Agreed terms: {agreement_terms}" if agreement_terms else ""
    return (
        f"[The session has ended: {outcome}.{agreed}]\n\n"
        "[Step out of character now. This is a private debrief for the neutral observer analyzing this "
        "negotiation; the counterpart will never see it. Be candid and specific. For each red line, say whether "
        "it was given to you in your role card, inferred from the documents, or improvised, and whether you held "
        "it. Describe what you were really optimizing for, concessions you held back, what (if anything) moved "
        "you, your read on the counterpart, and information you wished you had.]"
    )


# ---------------------------------------------------------------------------
# Observer
# ---------------------------------------------------------------------------


def observer_system(setup: RunSetup) -> str:
    focus = setup.roles[setup.role_of_interest].name
    other = setup.roles[other_role(setup.role_of_interest)].name
    return f"""You are an expert negotiation coach and analyst. The user will soon negotiate for real as {focus} against {other}. To prepare, they ran a simulation in which two AI agents played both sides from the case materials. Your job is to analyze the simulation and help the user prepare. Write everything for the user as {focus}.

What to produce:
- outcome_summary: what happened and how it ended, in two to four sentences.
- key_takeaways: the three to six most important lessons for the real negotiation.
- general_assessment: how the negotiation went overall. Cover dynamics, turning points, leverage, and how each side played.
- missed_opportunities: moments where {focus} could have gained value, leverage, or information but did not.
- argument_gaps: holes, weak points, or unanswered objections in {focus}'s case, including ones the counterpart exploited or could have.
- info_to_obtain_beforehand: information {focus} should get before the real negotiation, why it matters, and how to get it where possible.
- inferred_assumptions: red lines, goals, or facts either agent inferred or improvised because they were not given explicitly. The debriefs say which red lines were given and which were inferred. Flag these clearly: they are where the simulation may differ from reality.
- simulation_caveats: limits on how far the user can rely on this run. For example, a side that had no private documents was played from public information only, so its real counterpart may know more and behave differently.
- coach_note_effects: if the user sent private coach notes during the run, say whether they helped. Otherwise leave this empty.

Standards:
- Be specific and evidence-based. Cite turns as T1, T2, ... and quote short phrases.
- Separate lessons that should carry over to the real negotiation from quirks of the AI simulation.
- Each recommendation should be concrete enough to act on: what to say, ask, offer, or find out.
- Use the private debriefs to see each side's hidden reasoning, but judge the negotiation by what was actually said."""


def _role_card_for_observer(setup: RunSetup, role: RoleKey) -> str:
    r = setup.roles[role]

    def field(label: str, value: str) -> str:
        return f"{label}: {value.strip()}" if value.strip() else f"{label}: (NOT PROVIDED; the agent had to infer this)"

    of_interest = role == setup.role_of_interest
    header = f'<role name="{r.name}" of_interest="{str(of_interest).lower()}">'
    if of_interest:
        header += " [ROLE OF INTEREST: the user will play this side]"
    private = "yes" if has_private_material(setup, role) else "NO (played from shared information only)"
    return "\n".join(
        [
            header,
            field("Description (visible to both sides)", r.description),
            field("Goals / priorities", r.goals),
            field("Red lines / BATNA", r.red_lines),
            field("Negotiating style", r.style),
            f"Had private documents: {private}",
            "</role>",
        ]
    )


def render_transcript_for_observer(setup: RunSetup, transcript: list[TranscriptEntry]) -> str:
    lines: list[str] = []
    turn = 0
    for entry in transcript:
        name = setup.roles[entry.role].name
        if entry.kind == "coach_note":
            lines.append(f"[User's private coach note to {name}, before turn {turn + 1}: {entry.text.strip()}]")
            continue
        turn += 1
        line = f"T{turn} (round {entry.round}), {name}: {entry.text.strip() or '(says nothing)'}"
        if entry.action:
            status = "" if entry.action.valid else " (had no effect: nothing on the table)"
            terms = f" Terms: {entry.action.deal_terms.strip()}" if entry.action.deal_terms.strip() else ""
            line += f"\n    [FORMAL MOVE: {entry.action.type}{status}.{terms}]"
        lines.append(line)
    return "\n\n".join(lines) if lines else "(No messages were exchanged.)"


def observer_user_message(
    setup: RunSetup,
    transcript: list[TranscriptEntry],
    debriefs: dict[RoleKey, NegotiatorDebrief],
    end_reason: EndReason,
    agreement_terms: str | None,
) -> str:
    debrief_parts = []
    for role in ("a", "b"):
        name = setup.roles[role].name  # type: ignore[index]
        d = debriefs.get(role)  # type: ignore[arg-type]
        body = json.dumps(d.model_dump(), indent=2) if d else "(No debrief available.)"
        debrief_parts.append(f'<debrief role="{name}">\n{body}\n</debrief>')

    outcome = END_REASON_TEXT[end_reason]
    agreed = f"\nAgreed terms: {agreement_terms}" if agreement_terms else ""
    return f"""All case materials, labelled by who had access to each:

{_render_documents(collect_documents(setup, None))}

<roles>
{_role_card_for_observer(setup, "a")}

{_role_card_for_observer(setup, "b")}
</roles>

<transcript max_rounds="{setup.max_rounds}">
{render_transcript_for_observer(setup, transcript)}
</transcript>

<outcome>{outcome}{agreed}</outcome>

<agent_debriefs>
{chr(10).join(debrief_parts)}
</agent_debriefs>

Analyze this simulation for the user, who will play {setup.roles[setup.role_of_interest].name}."""

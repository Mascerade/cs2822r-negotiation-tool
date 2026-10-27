"""Pydantic models shared by the API, engine, and persistence layer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

RoleKey = Literal["a", "b"]
Visibility = Literal["a", "b", "shared"]
ActionType = Literal["propose_final_deal", "accept_deal", "reject_deal", "walk_away"]
RunStatus = Literal["running", "pausing", "paused", "debriefing", "analyzing", "complete", "error"]
EndReason = Literal["agreement", "walk_away", "max_rounds", "stopped", "error"]
CostPhase = Literal[
    "turn", "debrief", "observer", "analysis", "brief", "design", "synthesis", "quiz", "graph", "strategy"
]
CostAgent = Literal["a", "b", "observer"]


def other_role(role: RoleKey) -> RoleKey:
    return "b" if role == "a" else "a"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------


class RoleConfig(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""  # Public: who they are. Visible to both sides.
    goals: str = ""  # Private from here down.
    red_lines: str = ""
    style: str = ""


class ExtractedDocument(BaseModel):
    id: str
    filename: str
    text: str
    word_count: int
    est_tokens: int


class SetupDocument(BaseModel):
    id: str
    filename: str
    text: str
    visibility: Visibility


class RunSetup(BaseModel):
    roles: dict[RoleKey, RoleConfig]
    role_of_interest: RoleKey
    opening_role: RoleKey
    max_rounds: int = Field(default=8, ge=1, le=30)
    documents: list[SetupDocument] = []
    shared_context: str = ""
    private_context: dict[RoleKey, str] = Field(default_factory=lambda: {"a": "", "b": ""})

    @model_validator(mode="after")
    def _both_roles(self) -> RunSetup:
        if set(self.roles) != {"a", "b"}:
            raise ValueError("roles must define exactly 'a' and 'b'")
        return self


# ---------------------------------------------------------------------------
# Transcript
# ---------------------------------------------------------------------------


class NegotiationAction(BaseModel):
    type: ActionType
    deal_terms: str = ""
    tool_use_id: str = ""
    # False when the move had no effect, e.g. accepting with nothing on the table.
    valid: bool = True


class TranscriptEntry(BaseModel):
    kind: Literal["message", "coach_note"]
    # For messages: the speaker. For coach notes: the role the note was sent to.
    role: RoleKey
    round: int
    text: str
    action: NegotiationAction | None = None
    # The speaker's own thinking blocks, replayed verbatim to that agent on later turns
    # (required alongside tool calls when thinking is on). Never shown to the other side.
    thinking: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)


class Proposal(BaseModel):
    role: RoleKey
    terms: str
    round: int


# ---------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------


class CallUsage(BaseModel):
    model: str
    input_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0


class CostEntry(BaseModel):
    phase: CostPhase
    agent: CostAgent
    round: int | None = None
    model: str
    input_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    output_tokens: int
    usd: float
    # What the same call would have cost with no prompt caching at all.
    uncached_usd: float


class RoundCost(BaseModel):
    round: int
    a_usd: float
    b_usd: float
    total_usd: float
    cumulative_usd: float


class CostSummary(BaseModel):
    total_usd: float = 0.0
    by_agent: dict[CostAgent, float] = Field(default_factory=lambda: {"a": 0.0, "b": 0.0, "observer": 0.0})
    by_phase: dict[CostPhase, float] = Field(default_factory=lambda: {"turn": 0.0, "debrief": 0.0, "observer": 0.0})
    by_round: list[RoundCost] = []
    cache_savings_usd: float = 0.0


# ---------------------------------------------------------------------------
# Structured outputs (debriefs + observer analysis)
# ---------------------------------------------------------------------------


class RedLineNote(BaseModel):
    red_line: str = Field(description="A limit or walk-away point you operated under.")
    source: Literal["given", "inferred_from_documents", "improvised"] = Field(
        description="'given' if it was stated in your role card, 'inferred_from_documents' if you derived it "
        "from the case documents, 'improvised' if you made it up without a clear basis."
    )
    held: bool = Field(description="Whether you held this line through the negotiation.")
    notes: str = Field(description="Why you set it, and how it shaped your moves.")


class NegotiatorDebrief(BaseModel):
    red_lines: list[RedLineNote]
    priorities_and_reasoning: str = Field(description="What you were really optimizing for, and why.")
    concessions_considered_but_withheld: list[str] = Field(
        description="Concessions you would have made, or considered, but held back."
    )
    what_moved_me: str = Field(description="Arguments or moves by the counterpart that shifted your position, if any.")
    read_on_counterpart: str = Field(description="Your read of the counterpart's interests, pressure points, and bluffs.")
    information_i_lacked: list[str] = Field(description="Information you wished you had during the negotiation.")


class Insight(BaseModel):
    point: str
    evidence: str = Field(description="Quote or turn reference (e.g. 'T4') that supports the point.")
    recommendation: str = Field(description="What the role of interest should do in the real negotiation.")


class InfoNeed(BaseModel):
    item: str
    why_it_matters: str
    how_to_obtain: str


class InferredAssumption(BaseModel):
    role: str = Field(description="Name of the role that made the assumption.")
    assumption: str
    basis: str = Field(description="What the assumption was based on (documents, improvisation, ...).")
    implication: str = Field(description="How this affects what the simulation can tell the user.")


class ObserverAnalysis(BaseModel):
    outcome_summary: str
    key_takeaways: list[str]
    general_assessment: str
    missed_opportunities: list[Insight]
    argument_gaps: list[Insight]
    info_to_obtain_beforehand: list[InfoNeed]
    inferred_assumptions: list[InferredAssumption]
    simulation_caveats: list[str]
    coach_note_effects: str = Field(description="Effect of the user's private coach notes, or empty if none were sent.")


# ---------------------------------------------------------------------------
# Run record
# ---------------------------------------------------------------------------


class Run(BaseModel):
    id: str
    created_at: datetime = Field(default_factory=utcnow)
    # Set for v2 simulations: the case and experiment this run belongs to.
    case_id: str | None = None
    experiment_id: str | None = None
    setup: RunSetup
    status: RunStatus = "running"
    end_reason: EndReason | None = None
    current_round: int = 0
    transcript: list[TranscriptEntry] = []
    pending_proposal: Proposal | None = None
    agreement_terms: str | None = None
    debriefs: dict[RoleKey, NegotiatorDebrief] = {}
    analysis: ObserverAnalysis | None = None
    costs: list[CostEntry] = []
    cost_summary: CostSummary = Field(default_factory=CostSummary)
    error: str | None = None


class RunListItem(BaseModel):
    id: str
    created_at: datetime
    role_names: dict[RoleKey, str]
    role_of_interest: RoleKey
    status: RunStatus
    end_reason: EndReason | None
    rounds: int
    max_rounds: int
    total_usd: float


class CoachNoteIn(BaseModel):
    target_role: RoleKey
    text: str = Field(min_length=1, max_length=4000)

"""Pydantic models for v2 cases: the case model, experiments, synthesis, quiz, graph and strategy tests.

Two kinds of models live here:
- `*Out` models are what Sonnet returns through structured outputs. They use categorical
  fields ("high"/"medium"/"low") rather than numbers, because models label more reliably
  than they score.
- Everything else is what we store and serve. Numbers in those are computed in code.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .schemas import CostEntry, EndReason, utcnow

PrincipalKey = Literal["p1", "p2"]
DocOwner = Literal["p1", "p2", "shared"]
DocKind = Literal["role_brief", "official", "news", "social_media", "chat", "reference", "other"]
FactStatus = Literal["established", "single_source", "disputed", "debunked"]
Level = Literal["high", "medium", "low"]
# Leaning between the two principals, as the analyst labels it.
Leaning = Literal["strong_p1", "lean_p1", "neutral", "lean_p2", "strong_p2"]
CaseStatus = Literal[
    "analyzing", "ready", "designing", "simulating", "synthesizing", "explored", "error"
]
InsightKind = Literal["works", "counter_argument", "leverage", "risk", "find_out"]
SimLabel = Literal["supports", "contradicts", "not_testable"]
DocRelation = Literal["supported", "premise", "none", "contradicted"]
ExperimentStatus = Literal["queued", "running", "complete", "error", "stopped"]
StrategyTestStatus = Literal["matching", "simulating", "predicting", "done", "stopped", "error"]
ArtifactStatus = Literal["pending", "working", "ready", "error"]
# The guided flow. A case only moves forward, one step at a time, when the step's work is done.
Stage = Literal["explore", "learn", "strategize"]

LEVEL_VALUE: dict[str, float] = {"low": 0.25, "medium": 0.55, "high": 0.9}
LEANING_VALUE: dict[str, float] = {
    "strong_p1": -0.9,
    "lean_p1": -0.45,
    "neutral": 0.0,
    "lean_p2": 0.45,
    "strong_p2": 0.9,
}


def other_principal(key: PrincipalKey) -> PrincipalKey:
    return "p2" if key == "p1" else "p1"


# ---------------------------------------------------------------------------
# Citations
# ---------------------------------------------------------------------------


class Citation(BaseModel):
    doc_id: str
    quote: str
    stance: Literal["supports", "refutes"] = "supports"
    # Set by code: the quote was found in the document text.
    verified: bool = False


class CitationOut(BaseModel):
    doc_id: str = Field(description="The id attribute of the source document.")
    quote: str = Field(description="A short verbatim quote (one sentence or less) copied exactly from that document.")
    stance: Literal["supports", "refutes"] = Field(
        description="'supports' if the quote backs the statement, 'refutes' if it contradicts it."
    )


# ---------------------------------------------------------------------------
# Case model (Step 1: Understand)
# ---------------------------------------------------------------------------


class CaseDocument(BaseModel):
    id: str
    filename: str
    text: str
    word_count: int
    est_tokens: int
    owner: DocOwner = "shared"
    kind: DocKind = "other"
    summary: str = ""


class Party(BaseModel):
    key: PrincipalKey
    name: str
    description: str = ""
    interests: list[str] = []
    red_lines: list[str] = []
    batna: str = ""
    # What a negotiator on the other side would not know about this party.
    unknowns: list[str] = []


class Fact(BaseModel):
    id: str
    statement: str
    status: FactStatus
    importance: Level
    citations: list[Citation] = []

    @property
    def verified(self) -> bool:
        return any(c.verified for c in self.citations)


class Stakeholder(BaseModel):
    id: str
    name: str
    description: str = ""
    interests: list[str] = []
    power: float  # 0..1
    leaning: float  # -1 (with p1) .. +1 (with p2)


class Issue(BaseModel):
    id: str
    name: str
    description: str = ""
    importance: float  # 0..1


class CaseModel(BaseModel):
    title: str
    summary: str
    parties: list[Party]
    facts: list[Fact] = []
    stakeholders: list[Stakeholder] = []
    issues: list[Issue] = []

    def party(self, key: PrincipalKey) -> Party:
        return next(p for p in self.parties if p.key == key)


class PartyOut(BaseModel):
    name: str
    description: str = Field(description="Who they are, at most ten words.")
    interests: list[str] = Field(description="Up to four goals, most important first, each at most eight words.")
    red_lines: list[str] = Field(
        description="Up to four limits, each at most ten words. For a party whose brief is missing, your best inference."
    )
    batna: str = Field(description="Their best alternative to a deal, at most 15 words.")
    unknowns: list[str] = Field(
        description="Up to four important unknowns, each at most ten words (empty if their brief is present)."
    )


class DocumentLabelOut(BaseModel):
    doc_id: str
    owner: Literal["principal_1", "principal_2", "shared"] = Field(
        description="Whose private material this is, or 'shared' if both sides would have it."
    )
    kind: DocKind
    summary: str = Field(description="What the document is, at most eight words.")


class FactOut(BaseModel):
    statement: str = Field(description="One atomic claim, at most 15 words.")
    status: FactStatus = Field(
        description="established: official or consistent across independent sources. single_source: one source only. "
        "disputed: sources conflict. debunked: a rumor another source credibly refutes."
    )
    importance: Level = Field(description="How much this matters for the negotiation.")
    citations: list[CitationOut]


class StakeholderOut(BaseModel):
    name: str
    description: str = Field(description="At most ten words.")
    interests: list[str] = Field(description="Up to three, each at most six words.")
    power: Level = Field(description="Ability to affect the outcome.")
    leaning: Leaning = Field(description="Which principal this stakeholder tends to side with.")


class IssueOut(BaseModel):
    name: str = Field(description="At most four words.")
    description: str = Field(description="At most ten words.")
    importance: Level


class AnalystOut(BaseModel):
    title: str = Field(description="A short title for the case, at most six words.")
    summary: str = Field(description="The situation in one sentence, at most 25 words.")
    principal_1: PartyOut
    principal_2: PartyOut
    materials_written_for: Literal["principal_1", "principal_2"] = Field(
        description="Whose perspective the private materials are written for (the person preparing)."
    )
    documents: list[DocumentLabelOut]
    facts: list[FactOut] = Field(description="12 to 25 facts that matter most, including notable rumors.")
    stakeholders: list[StakeholderOut] = Field(description="2 to 6 actors beyond the two principals.")
    issues: list[IssueOut] = Field(description="2 to 4 issues to be negotiated.")


# ---------------------------------------------------------------------------
# Experiments (Step 1: Explore)
# ---------------------------------------------------------------------------


class CounterpartProfile(BaseModel):
    id: str
    label: str
    summary: str
    priorities: list[str] = []
    red_lines: list[str] = []
    batna: str = ""
    style: str = ""
    plausibility: Level = "medium"
    basis: str = ""


class Strategy(BaseModel):
    id: str
    name: str
    summary: str
    moves: list[str] = []
    hypothesis: str = ""
    source: Literal["designer", "user_test"] = "designer"


class SimOutcome(BaseModel):
    end_reason: EndReason
    agreement_terms: str | None = None
    rounds: int = 0


class Experiment(BaseModel):
    id: str
    strategy_id: str
    profile_id: str
    opening: Literal["user", "counterpart"] = "user"
    run_id: str | None = None
    status: ExperimentStatus = "queued"
    current_round: int = 0
    outcome: SimOutcome | None = None
    error: str | None = None


class ProfileOut(BaseModel):
    label: str = Field(description="Two to four words, e.g. 'Cautious protector'.")
    summary: str = Field(description="Who the counterpart is under this hypothesis, one sentence, at most 20 words.")
    priorities: list[str]
    red_lines: list[str]
    batna: str
    style: str
    plausibility: Level
    basis: str = Field(description="Which shared materials make this hypothesis plausible.")


class StrategyOut(BaseModel):
    name: str = Field(description="Two to five words.")
    summary: str = Field(description="The approach in one sentence, at most 20 words.")
    moves: list[str] = Field(description="Three or four concrete moves, each at most 12 words.")
    hypothesis: str = Field(description="What running this strategy will tell us, at most 15 words.")


class DesignerOut(BaseModel):
    profiles: list[ProfileOut] = Field(description="3 or 4 distinct hypotheses about the counterpart's hidden brief.")
    strategies: list[StrategyOut] = Field(description="4 to 6 diverse strategies for the user's side.")


class BriefMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class BriefReplyOut(BaseModel):
    reply: str = Field(description="One or two short sentences, at most 30 words.")


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------


class Confidence(BaseModel):
    score: int | None  # None when flagged
    band: Literal["low", "medium", "high", "flagged"]
    k: int
    n: int
    profiles_covered: int
    profiles_total: int
    doc_evidence: float
    early_read: bool = False
    explanation: str


class Insight(BaseModel):
    id: str
    kind: InsightKind
    statement: str
    detail: str = ""
    supporting: list[str] = []  # experiment ids
    contradicting: list[str] = []
    citations: list[Citation] = []
    confidence: Confidence


class StrategySummary(BaseModel):
    strategy_id: str
    takeaway: str
    deals: int = 0
    total: int = 0


class Synthesis(BaseModel):
    headline: str
    insights: list[Insight]
    strategies: list[StrategySummary]


class SimLabelOut(BaseModel):
    experiment_id: str
    label: SimLabel


class InsightOut(BaseModel):
    kind: InsightKind
    statement: str = Field(description="What the user should remember, at most 14 words.")
    detail: str = Field(description="Why, with one specific from the simulations. At most 35 words.")
    sim_labels: list[SimLabelOut] = Field(description="One label for every experiment.")
    doc_relation: DocRelation = Field(
        description="supported: the documents directly back it. premise: they back its premise. none: no document "
        "evidence. contradicted: the documents contradict it."
    )
    citations: list[CitationOut]


class StrategySummaryOut(BaseModel):
    strategy_id: str
    takeaway: str = Field(description="How this strategy fared, at most 15 words.")


class SynthesisOut(BaseModel):
    headline: str = Field(description="The single most important conclusion, at most 14 words.")
    insights: list[InsightOut] = Field(description="8 to 12 insights across all kinds.")
    strategies: list[StrategySummaryOut]


# ---------------------------------------------------------------------------
# Quiz (Step 2)
# ---------------------------------------------------------------------------


class SourceRef(BaseModel):
    type: Literal["doc", "sim"]
    doc_id: str | None = None
    quote: str | None = None
    verified: bool = False
    experiment_id: str | None = None
    round: int | None = None


class QuizRetry(BaseModel):
    """The same point asked a different way, for the second try after a miss."""

    prompt: str
    options: list[str]
    correct_index: int


class QuizQuestion(BaseModel):
    id: str
    kind: Literal["true_false", "single_choice"]
    topic: Literal["fact", "rumor", "counterpart", "insight", "unknown"]
    prompt: str = Field(description="At most 20 words.")
    options: list[str]
    correct_index: int
    explanation: str
    sources: list[SourceRef] = []
    retry: QuizRetry | None = None

    def second_try(self) -> QuizRetry:
        """Quizzes written before retries existed fall back to asking the same question again."""
        return self.retry or QuizRetry(prompt=self.prompt, options=self.options, correct_index=self.correct_index)


class QuizAnswer(BaseModel):
    question_id: str
    choice: int
    correct: bool
    # 1 = the first pass, which is the score; 2 = the second try on a missed question.
    attempt: Literal[1, 2] = 1
    answered_at: datetime = Field(default_factory=utcnow)


class Quiz(BaseModel):
    questions: list[QuizQuestion]
    answers: list[QuizAnswer] = []


class SourceRefOut(BaseModel):
    type: Literal["doc", "sim"]
    doc_id: str = Field(description="For type 'doc': the document id. Otherwise empty.")
    quote: str = Field(description="For type 'doc': a short verbatim quote. Otherwise empty.")
    experiment_id: str = Field(description="For type 'sim': the experiment id. Otherwise empty.")
    round: int = Field(description="For type 'sim': the round number. Otherwise 0.")


class QuizQuestionOut(BaseModel):
    kind: Literal["true_false", "single_choice"]
    topic: Literal["fact", "rumor", "counterpart", "insight", "unknown"]
    prompt: str
    options: list[str] = Field(description="For true_false exactly ['True', 'False']. For single_choice 3 or 4 options, each at most eight words.")
    correct_index: int
    explanation: str = Field(description="One sentence, at most 25 words: why, and what to do with it.")
    sources: list[SourceRefOut]
    retry_prompt: str = Field(description="The same point asked a different way for a second try: new wording, never a copy. At most 20 words.")
    retry_options: list[str] = Field(description="Options for the retry. For true_false exactly ['True', 'False']. For single_choice 3 or 4 new options, each at most eight words.")
    retry_correct_index: int


class QuizOut(BaseModel):
    questions: list[QuizQuestionOut] = Field(description="8 to 12 questions, most important first.")


class QuizRetryOut(BaseModel):
    question_id: str
    prompt: str = Field(description="The same point asked a different way: new wording, never a copy. At most 20 words.")
    options: list[str] = Field(description="For a true_false question exactly ['True', 'False']. Otherwise 3 or 4 new options, each at most eight words.")
    correct_index: int


class QuizRetriesOut(BaseModel):
    retries: list[QuizRetryOut] = Field(description="One per question, in the same order.")


class AnswerIn(BaseModel):
    question_id: str
    choice: int
    attempt: Literal[1, 2] = 1


# ---------------------------------------------------------------------------
# Graph (Step 3)
# ---------------------------------------------------------------------------

NodeKind = Literal["principal", "stakeholder", "issue", "batna"]
EdgeKind = Literal["influence", "coalition"]


class GraphNode(BaseModel):
    id: str
    kind: NodeKind
    label: str
    owner: PrincipalKey | None = None  # principals and BATNAs
    size: float  # 0..1: power, importance or strength
    leaning: float = 0.0  # -1 (p1) .. +1 (p2)
    grounded: bool = True
    note: str = ""
    x: float = 0.5  # set by graph_layout, normalized
    y: float = 0.5


class GraphEdge(BaseModel):
    id: str
    kind: EdgeKind
    source: str
    target: str
    strength: float  # 0..1
    grounded: bool = True


class DealStrip(BaseModel):
    # 0 = the user's ideal outcome, 1 = the counterpart's ideal outcome.
    user_walkaway: float
    counterpart_band: tuple[float, float]
    predicted: float
    user_walkaway_label: str = ""
    counterpart_band_label: str = ""
    predicted_label: str = ""


class GraphState(BaseModel):
    user_side: PrincipalKey
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    deal: DealStrip


class InfluenceOut(BaseModel):
    source: str = Field(description="Stakeholder or principal name exactly as listed.")
    target: str = Field(description="Stakeholder or principal name exactly as listed.")
    strength: Level
    grounded: bool = Field(description="True if the documents show this influence, false if inferred from simulations.")


class IssueSplitOut(BaseModel):
    issue: str = Field(description="Issue name exactly as listed.")
    likely_winner: Leaning = Field(description="Which principal is predicted to get their way on this issue.")


class GraphOut(BaseModel):
    influences: list[InfluenceOut] = Field(description="3 to 10 directed influence links.")
    coalitions: list[list[str]] = Field(description="Pairs of names predicted to act together. Often empty.")
    issue_splits: list[IssueSplitOut]
    batna_strength_p1: Level
    batna_strength_p2: Level
    user_walkaway: float = Field(description="0 = user's ideal, 1 = counterpart's ideal. The user's walk-away point.")
    counterpart_band_low: float
    counterpart_band_high: float
    predicted_outcome: float
    user_walkaway_label: str = Field(description="At most six words.")
    counterpart_band_label: str = Field(description="At most six words.")
    predicted_label: str = Field(description="At most six words.")


# ---------------------------------------------------------------------------
# Strategy tests (Step 3)
# ---------------------------------------------------------------------------


class NodeChange(BaseModel):
    node_id: str
    leaning_after: float | None = None
    size_after: float | None = None
    badge: str
    reason: str = ""


class CounterArgument(BaseModel):
    text: str
    experiment_id: str | None = None
    round: int | None = None


class Prediction(BaseModel):
    summary: str
    changes: list[NodeChange]
    counter_arguments: list[CounterArgument]
    deals: int
    total: int
    typical_terms: str
    after: GraphState
    confidence: Confidence


class StrategyTest(BaseModel):
    id: str
    text: str
    created_at: datetime = Field(default_factory=utcnow)
    status: StrategyTestStatus = "matching"
    strategy: Strategy | None = None
    match_rationale: str = ""
    reused_experiment_ids: list[str] = []
    experiment_ids: list[str] = []
    prediction: Prediction | None = None
    error: str | None = None


class MatchOut(BaseModel):
    matching_experiment_ids: list[str] = Field(description="Experiments whose strategy shares the core moves. May be empty.")
    same_core_moves: bool
    rationale: str = Field(description="One sentence.")
    strategy: StrategyOut = Field(description="The user's idea restated as a strategy.")


class NodeChangeOut(BaseModel):
    node_id: str = Field(description="A node id exactly as listed.")
    leaning_after: Leaning | None = None
    size_after: Level | None = None
    badge: str = Field(description="At most five words, e.g. 'Mayor: opposed to neutral'.")
    reason: str = Field(description="At most 15 words, citing what happened in the simulations.")


class CounterArgumentOut(BaseModel):
    text: str = Field(description="The objection as the counterpart put it, at most 20 words.")
    experiment_id: str
    round: int


class PredictionOut(BaseModel):
    summary: str = Field(description="What this strategy does to the negotiation, one sentence, at most 20 words.")
    changes: list[NodeChangeOut] = Field(description="Only nodes that actually change. At most six.")
    counter_arguments: list[CounterArgumentOut] = Field(description="Up to four main objections.")
    typical_terms: str = Field(description="The usual outcome, at most 15 words.")
    predicted_outcome_after: float = Field(description="New deal position: 0 = user's ideal, 1 = counterpart's ideal.")
    predicted_label_after: str = Field(description="At most six words.")
    sim_labels: list[SimLabelOut] = Field(
        description="For each listed experiment: does it support the claim that this strategy improves the user's outcome?"
    )
    doc_relation: DocRelation
    citations: list[CitationOut]


class StrategyIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


# ---------------------------------------------------------------------------
# Case record
# ---------------------------------------------------------------------------


class ExploreSettings(BaseModel):
    n_sims: int = Field(default=8, ge=2, le=16)
    max_rounds: int = Field(default=6, ge=2, le=12)


class Case(BaseModel):
    id: str
    created_at: datetime = Field(default_factory=utcnow)
    status: CaseStatus = "analyzing"
    stage: Stage = "explore"
    phase_detail: str = ""
    documents: list[CaseDocument] = []
    skipped_files: list[str] = []
    model: CaseModel | None = None
    user_side: PrincipalKey = "p1"
    brief: list[BriefMessage] = []
    settings: ExploreSettings = Field(default_factory=ExploreSettings)
    profiles: list[CounterpartProfile] = []
    strategies: list[Strategy] = []
    experiments: list[Experiment] = []
    synthesis: Synthesis | None = None
    quiz: Quiz | None = None
    quiz_status: ArtifactStatus = "pending"
    graph: GraphState | None = None
    graph_status: ArtifactStatus = "pending"
    strategy_tests: list[StrategyTest] = []
    costs: list[CostEntry] = []
    sim_costs_usd: float = 0.0
    error: str | None = None

    def doc(self, doc_id: str) -> CaseDocument | None:
        return next((d for d in self.documents if d.id == doc_id), None)

    @property
    def counterpart_side(self) -> PrincipalKey:
        return other_principal(self.user_side)

    @property
    def total_usd(self) -> float:
        return sum(c.usd for c in self.costs) + self.sim_costs_usd


class CaseListItem(BaseModel):
    id: str
    created_at: datetime
    title: str
    status: CaseStatus
    stage: Stage
    user_name: str | None
    counterpart_name: str | None
    documents: int
    total_usd: float


class SideIn(BaseModel):
    side: PrincipalKey


class BriefIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)

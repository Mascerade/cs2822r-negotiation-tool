"""Canned structured outputs for the case pipeline, used by demo mode and the test fake.

Each builder reads the ids it needs (documents, experiments, nodes) out of the prompt it
was given, so the real builders downstream (citation checks, scoring, layout) run on
demo data exactly as they would on Sonnet's output.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from .case_schemas import (
    AnalystOut,
    BriefReplyOut,
    CitationOut,
    CounterArgumentOut,
    DesignerOut,
    DocumentLabelOut,
    FactOut,
    GraphOut,
    InfluenceOut,
    InsightOut,
    IssueOut,
    IssueSplitOut,
    MatchOut,
    NodeChangeOut,
    PartyOut,
    PredictionOut,
    ProfileOut,
    QuizOut,
    QuizQuestionOut,
    SimLabelOut,
    SourceRefOut,
    StakeholderOut,
    StrategyOut,
    StrategySummaryOut,
    SynthesisOut,
)

_DOC_RE = re.compile(r'<document id="([^"]+)" filename="([^"]+)"[^>]*>\n(.*?)\n</document>', re.S)
_EXP_RE = re.compile(r'<experiment id="([^"]+)"')
_STRATEGY_ID_RE = re.compile(r"\[(st\d+)\]")
_NODE_RE = re.compile(r"^- ((?:s|i)\d+) \((stakeholder|issue)\)", re.M)
_NAMES_RE = re.compile(r"p1 is (.+?); p2 is (.+?)\.")
_YOU_ARE_RE = re.compile(r"\bYou are (?:an? |the )?([\w' -]{3,40}?)(?: in the | in | from |[.,])")


def _docs(prompt: str) -> list[tuple[str, str, str]]:
    return _DOC_RE.findall(prompt)


def _first_words(text: str, n: int = 9) -> str:
    return " ".join(text.split()[:n])


def _experiments(prompt: str) -> list[str]:
    return list(dict.fromkeys(_EXP_RE.findall(prompt)))


def analyst(_system: str, prompt: str) -> AnalystOut:
    docs = _docs(prompt)
    me = "Your side"
    for _, _, text in docs:
        match = _YOU_ARE_RE.search(text)
        if match:
            found = match.group(1).strip()
            me = found[0].upper() + found[1:]
            break
    brief_id = docs[0][0] if docs else "d1"
    labels = [
        DocumentLabelOut(
            doc_id=doc_id,
            owner="principal_1" if i == 0 else "shared",
            kind="role_brief" if i == 0 else "reference",
            summary=f"(Demo) {filename}",
        )
        for i, (doc_id, filename, _) in enumerate(docs)
    ]
    facts = []
    for i, (doc_id, filename, text) in enumerate(docs[:8]):
        facts.append(
            FactOut(
                statement=f"(Demo) {filename} opens with: {_first_words(text, 12)}",
                status=["established", "single_source", "disputed", "debunked"][i % 4],
                importance=["high", "medium", "low"][i % 3],
                citations=[CitationOut(doc_id=doc_id, quote=_first_words(text), stance="supports")],
            )
        )
    facts.append(
        FactOut(
            statement="(Demo) A claim whose quote cannot be found in any document.",
            status="single_source",
            importance="low",
            citations=[CitationOut(doc_id=brief_id, quote="this sentence does not appear anywhere at all", stance="supports")],
        )
    )
    return AnalystOut(
        title="(Demo) Negotiation case",
        summary="Demo mode: this case model is canned. Run with an API key for a real analysis of your materials.",
        principal_1=PartyOut(
            name=me,
            description="The side the private materials are written for.",
            interests=["Meet the mandate on time", "Keep the situation calm", "Protect the reputation of the office"],
            red_lines=["Everyone must be accounted for", "Safety comes first"],
            batna="Escalate to headquarters and proceed without local cooperation",
            unknowns=[],
        ),
        principal_2=PartyOut(
            name="The other side",
            description="The counterpart across the table.",
            interests=["Keep the community stable", "Avoid costs the town cannot carry"],
            red_lines=["No measures that split families"],
            batna="Appeal publicly and delay",
            unknowns=["Their real budget", "How much pressure they face from residents", "Their own deadline"],
        ),
        materials_written_for="principal_1",
        documents=labels,
        facts=facts,
        stakeholders=[
            StakeholderOut(name="Headquarters", description="Your superiors.", interests=["Fast results"], power="high", leaning="strong_p1"),
            StakeholderOut(name="Local residents", description="People in the town.", interests=["Safety", "Calm"], power="medium", leaning="lean_p2"),
            StakeholderOut(name="Aid organizations", description="NGOs on the ground.", interests=["Access", "Dignity"], power="medium", leaning="neutral"),
            StakeholderOut(name="The press", description="National and international media.", interests=["A story"], power="low", leaning="lean_p2"),
        ],
        issues=[
            IssueOut(name="Timeline", description="How fast things must happen.", importance="high"),
            IssueOut(name="Where people stay", description="Central site or in place.", importance="high"),
            IssueOut(name="Who pays", description="Compensation and costs.", importance="medium"),
        ],
    )


def designer(_system: str, _prompt: str) -> DesignerOut:
    profiles = [
        ("Cautious protector", "Wants calm and no headlines; will trade time for control.", "high"),
        ("Budget hawk", "Cares most about who pays; flexible on everything else.", "medium"),
        ("Community champion", "Will not accept anything that splits families.", "medium"),
    ]
    strategies = [
        ("Interest-based problem solving", "Open with shared goals and explore interests before positions."),
        ("Firm anchor", "Open with the full mandate and concede slowly."),
        ("Creative package", "Meet the red lines in an unexpected way: register people where they are."),
        ("Coalition first", "Bring the aid organizations in before the formal talk."),
    ]
    return DesignerOut(
        profiles=[
            ProfileOut(
                label=label,
                summary=f"(Demo) {summary}",
                priorities=["Keep the town calm", "Control the costs"],
                red_lines=["No forced removals without notice"],
                batna="Delay and appeal",
                style="Polite but stubborn",
                plausibility=plaus,  # type: ignore[arg-type]
                basis="(Demo) Inferred from the shared materials.",
            )
            for label, summary, plaus in profiles
        ],
        strategies=[
            StrategyOut(
                name=name,
                summary=f"(Demo) {summary}",
                moves=["Name the shared goal", "Ask what they need", "Offer a concrete trade"],
                hypothesis="(Demo) Whether this approach moves the counterpart.",
            )
            for name, summary in strategies
        ],
    )


def brief(_system: str, _prompt: str) -> BriefReplyOut:
    return BriefReplyOut(reply="(Demo) Got it. I'll make sure at least one experiment tests that idea.")


def synthesizer(_system: str, prompt: str) -> SynthesisOut:
    exps = _experiments(prompt)
    docs = _docs(prompt)
    cite = [CitationOut(doc_id=docs[0][0], quote=_first_words(docs[0][2]), stance="supports")] if docs else []
    texts = [
        ("works", "Opening with the shared goal lowered the temperature in most runs.", "supported"),
        ("counter_argument", "Expect them to object that a central site splits families.", "premise"),
        ("leverage", "Your ability to bring in aid organizations matters more than you think.", "none"),
        ("risk", "A hard anchor triggered a walkout against the community champion.", "none"),
        ("find_out", "Find out the town's real budget before you go in.", "none"),
        ("works", "Registering people where they are satisfied both red lines.", "supported"),
    ]
    insights = []
    for j, (kind, statement, relation) in enumerate(texts):
        labels = [
            SimLabelOut(experiment_id=e, label="supports" if (i + j) % 3 else ("contradicts" if j % 2 else "not_testable"))
            for i, e in enumerate(exps)
        ]
        insights.append(
            InsightOut(
                kind=kind,  # type: ignore[arg-type]
                statement=f"(Demo) {statement}",
                detail="(Demo) Placeholder detail. A real run explains what happened in the simulations.",
                sim_labels=labels,
                doc_relation=relation,  # type: ignore[arg-type]
                citations=cite if relation != "none" else [],
            )
        )
    strategy_ids = list(dict.fromkeys(_STRATEGY_ID_RE.findall(prompt)))
    return SynthesisOut(
        headline="(Demo) Lead with shared goals and a creative way to meet your red lines.",
        insights=insights,
        strategies=[StrategySummaryOut(strategy_id=s, takeaway="(Demo) Mixed results.") for s in strategy_ids],
    )


def quiz(_system: str, prompt: str) -> QuizOut:
    docs = _docs(prompt)
    exps = _experiments(prompt) or ["e1"]
    doc_id, _, text = docs[0] if docs else ("d1", "", "")
    doc_src = SourceRefOut(type="doc", doc_id=doc_id, quote=_first_words(text), experiment_id="", round=0)
    sim_src = SourceRefOut(type="sim", doc_id="", quote="", experiment_id=exps[0], round=2)
    return QuizOut(
        questions=[
            QuizQuestionOut(
                kind="true_false",
                topic="rumor",
                prompt="(Demo) The rumor about disease at the clinic was confirmed by the hospital.",
                options=["True", "False"],
                correct_index=1,
                explanation="(Demo) The hospital denied it. Don't repeat the rumor at the table.",
                sources=[doc_src],
            ),
            QuizQuestionOut(
                kind="single_choice",
                topic="insight",
                prompt="(Demo) Which opening worked best across the simulations?",
                options=["A firm anchor", "Shared goals first", "Silence", "An ultimatum"],
                correct_index=1,
                explanation="(Demo) Shared goals lowered the temperature. Start there.",
                sources=[sim_src],
            ),
            QuizQuestionOut(
                kind="single_choice",
                topic="counterpart",
                prompt="(Demo) What does the other side most likely care about?",
                options=["Headlines", "Keeping the community calm", "Your career", "Nothing"],
                correct_index=1,
                explanation="(Demo) Every profile put community calm first. Offer them a way to keep it.",
                sources=[sim_src],
            ),
            QuizQuestionOut(
                kind="true_false",
                topic="fact",
                prompt="(Demo) You must finish within a fixed deadline.",
                options=["True", "False"],
                correct_index=0,
                explanation="(Demo) The brief sets a deadline. Use it to create urgency, carefully.",
                sources=[doc_src],
            ),
        ]
    )


def graph(_system: str, prompt: str) -> GraphOut:
    names = _NAMES_RE.search(prompt)
    p1 = "Your side"
    p2 = "The other side"
    match = re.search(r"principal_1 is (.+?); principal_2 is (.+?)\.", prompt)
    if match:
        p1, p2 = match.group(1), match.group(2)
    elif names:
        p1, p2 = names.group(1), names.group(2)
    return GraphOut(
        influences=[
            InfluenceOut(source="Headquarters", target=p1, strength="high", grounded=True),
            InfluenceOut(source="Local residents", target=p2, strength="high", grounded=True),
            InfluenceOut(source="Aid organizations", target=p2, strength="medium", grounded=False),
            InfluenceOut(source="The press", target="Headquarters", strength="low", grounded=False),
        ],
        coalitions=[["Local residents", "Aid organizations"]],
        issue_splits=[
            IssueSplitOut(issue="Timeline", likely_winner="lean_p1"),
            IssueSplitOut(issue="Where people stay", likely_winner="lean_p2"),
            IssueSplitOut(issue="Who pays", likely_winner="neutral"),
        ],
        batna_strength_p1="medium",
        batna_strength_p2="low",
        user_walkaway=0.7,
        counterpart_band_low=0.3,
        counterpart_band_high=0.55,
        predicted_outcome=0.5,
        user_walkaway_label="Everyone registered in two weeks",
        counterpart_band_label="Families stay together",
        predicted_label="Phased registration, partly in place",
    )


def matcher(_system: str, prompt: str) -> MatchOut:
    idea = prompt.rsplit("The user's idea:\n", 1)[-1].strip()
    reuse = "reuse" in idea.lower()
    first = re.search(r"^- (e\d+):", prompt, re.M)
    return MatchOut(
        matching_experiment_ids=[first.group(1)] if reuse and first else [],
        same_core_moves=reuse,
        rationale="(Demo) " + ("Matches an experiment already run." if reuse else "Nothing like this has been run yet."),
        strategy=StrategyOut(
            name=idea[:40] or "Your idea",
            summary=f"(Demo) {idea}",
            moves=["Put the idea on the table", "Ask what it would take", "Trade for what you need"],
            hypothesis="(Demo) Whether this idea improves your outcome.",
        ),
    )


def predictor(_system: str, prompt: str) -> PredictionOut:
    exps = _experiments(prompt)
    nodes = _NODE_RE.findall(prompt)
    changes = []
    stakeholders = [n for n, kind in nodes if kind == "stakeholder"]
    issues = [n for n, kind in nodes if kind == "issue"]
    if len(stakeholders) > 1:
        changes.append(NodeChangeOut(node_id=stakeholders[1], leaning_after="lean_p1", size_after=None, badge="Residents: wary to supportive", reason="(Demo) They softened once families stayed together."))
    if issues:
        changes.append(NodeChangeOut(node_id=issues[-1], leaning_after="lean_p1", size_after=None, badge="Costs: now in your favor", reason="(Demo) Aid organizations offered to cover part of it."))
    return PredictionOut(
        summary="(Demo) This strategy brings the residents around and moves the likely deal toward you.",
        changes=changes,
        counter_arguments=[
            CounterArgumentOut(text="(Demo) Who guarantees people stay where they are registered?", experiment_id=exps[0] if exps else "", round=2)
        ],
        typical_terms="(Demo) Registration in place within ten days, with weekly check-ins.",
        predicted_outcome_after=0.35,
        predicted_label_after="Registration in place",
        sim_labels=[SimLabelOut(experiment_id=e, label="supports" if i % 3 != 2 else "contradicts") for i, e in enumerate(exps)],
        doc_relation="none",
        citations=[],
    )


BUILDERS: dict[type[BaseModel], Callable[[str, str], Any]] = {
    AnalystOut: analyst,
    DesignerOut: designer,
    BriefReplyOut: brief,
    SynthesisOut: synthesizer,
    QuizOut: quiz,
    GraphOut: graph,
    MatchOut: matcher,
    PredictionOut: predictor,
}

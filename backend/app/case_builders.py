"""Turn Sonnet's structured outputs into stored case state.

This is where model labels become numbers, citations get verified, ids get assigned and
anything referring to an unknown document, experiment or node is dropped.
"""

from __future__ import annotations

import random

from .case_schemas import (
    LEANING_VALUE,
    LEVEL_VALUE,
    AnalystOut,
    Case,
    CaseModel,
    Citation,
    CitationOut,
    CounterArgument,
    CounterpartProfile,
    DealStrip,
    DesignerOut,
    DocRelation,
    Experiment,
    Fact,
    GraphEdge,
    GraphNode,
    GraphOut,
    GraphState,
    Insight,
    Issue,
    NodeChange,
    Party,
    PartyOut,
    Prediction,
    PredictionOut,
    PrincipalKey,
    Quiz,
    QuizOut,
    QuizQuestion,
    QuizRetriesOut,
    QuizRetry,
    SimLabelOut,
    SourceRef,
    Stakeholder,
    Strategy,
    StrategyOut,
    StrategySummary,
    Synthesis,
    SynthesisOut,
)
from .citations import quote_in_text
from .confidence import compute
from .graph_layout import layout

_PRINCIPAL = {"principal_1": "p1", "principal_2": "p2"}


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def verify_citations(case: Case, citations: list[CitationOut]) -> list[Citation]:
    result = []
    for c in citations:
        doc = case.doc(c.doc_id)
        if doc is None or not c.quote.strip():
            continue
        result.append(Citation(doc_id=c.doc_id, quote=c.quote.strip(), stance=c.stance, verified=quote_in_text(c.quote, doc.text)))
    return result


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def _party(key: PrincipalKey, out: PartyOut) -> Party:
    return Party(
        key=key,
        name=out.name.strip() or key.upper(),
        description=out.description,
        interests=out.interests,
        red_lines=out.red_lines,
        batna=out.batna,
        unknowns=out.unknowns,
    )


def apply_analysis(case: Case, out: AnalystOut) -> None:
    labels = {label.doc_id: label for label in out.documents}
    for doc in case.documents:
        label = labels.get(doc.id)
        if label is None:
            continue
        doc.owner = _PRINCIPAL.get(label.owner, "shared")  # type: ignore[assignment]
        doc.kind = label.kind
        doc.summary = label.summary

    facts = [
        Fact(
            id=f"f{i}",
            statement=f.statement,
            status=f.status,
            importance=f.importance,
            citations=verify_citations(case, f.citations),
        )
        for i, f in enumerate(out.facts, start=1)
    ]
    importance_rank = {"high": 0, "medium": 1, "low": 2}
    facts.sort(key=lambda f: importance_rank[f.importance])

    case.model = CaseModel(
        title=out.title.strip() or "Untitled negotiation",
        summary=out.summary,
        parties=[_party("p1", out.principal_1), _party("p2", out.principal_2)],
        facts=facts,
        stakeholders=[
            Stakeholder(
                id=f"s{i}",
                name=s.name,
                description=s.description,
                interests=s.interests,
                power=LEVEL_VALUE[s.power],
                leaning=LEANING_VALUE[s.leaning],
            )
            for i, s in enumerate(out.stakeholders[:6], start=1)
        ],
        issues=[
            Issue(id=f"i{i}", name=s.name, description=s.description, importance=LEVEL_VALUE[s.importance])
            for i, s in enumerate(out.issues[:4], start=1)
        ],
    )
    case.user_side = _PRINCIPAL[out.materials_written_for]  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Design
# ---------------------------------------------------------------------------


def strategy_from_out(strategy_id: str, out: StrategyOut, source: str = "designer") -> Strategy:
    return Strategy(
        id=strategy_id,
        name=out.name,
        summary=out.summary,
        moves=out.moves,
        hypothesis=out.hypothesis,
        source=source,  # type: ignore[arg-type]
    )


def apply_design(case: Case, out: DesignerOut) -> None:
    case.profiles = [
        CounterpartProfile(
            id=f"c{i}",
            label=p.label,
            summary=p.summary,
            priorities=p.priorities,
            red_lines=p.red_lines,
            batna=p.batna,
            style=p.style,
            plausibility=p.plausibility,
            basis=p.basis,
        )
        for i, p in enumerate(out.profiles[:4], start=1)
    ]
    case.strategies = [strategy_from_out(f"st{i}", s) for i, s in enumerate(out.strategies[:6], start=1)]


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------


def _score_labels(
    case: Case,
    labels: list[SimLabelOut],
    relation: DocRelation,
    citations: list[Citation],
    *,
    allowed: set[str],
    early_read: bool = False,
):
    by_id = {e.id: e for e in case.experiments}
    supporting = [l.experiment_id for l in labels if l.label == "supports" and l.experiment_id in allowed]
    contradicting = [l.experiment_id for l in labels if l.label == "contradicts" and l.experiment_id in allowed]
    supporting = list(dict.fromkeys(supporting))
    contradicting = [e for e in dict.fromkeys(contradicting) if e not in supporting]
    confidence = compute(
        k=len(supporting),
        n=len(supporting) + len(contradicting),
        profiles_covered=len({by_id[e].profile_id for e in supporting}),
        # Diversity is measured against every guess we made about the counterpart.
        profiles_total=len(case.profiles),
        relation=relation,
        has_verified_citation=any(c.verified for c in citations),
        early_read=early_read,
    )
    return supporting, contradicting, confidence


def _finished(case: Case) -> list[Experiment]:
    return [e for e in case.experiments if e.status == "complete" and e.outcome is not None]


def build_synthesis(case: Case, out: SynthesisOut) -> Synthesis:
    allowed = {e.id for e in _finished(case)}
    insights = []
    for i, item in enumerate(out.insights, start=1):
        citations = verify_citations(case, item.citations)
        supporting, contradicting, confidence = _score_labels(
            case, item.sim_labels, item.doc_relation, citations, allowed=allowed
        )
        insights.append(
            Insight(
                id=f"in{i}",
                kind=item.kind,
                statement=item.statement,
                detail=item.detail,
                supporting=supporting,
                contradicting=contradicting,
                citations=citations,
                confidence=confidence,
            )
        )
    insights.sort(key=lambda x: -(x.confidence.score if x.confidence.score is not None else -1))

    takeaways = {s.strategy_id: s.takeaway for s in out.strategies}
    summaries = []
    for strategy in case.strategies:
        exps = [e for e in _finished(case) if e.strategy_id == strategy.id]
        summaries.append(
            StrategySummary(
                strategy_id=strategy.id,
                takeaway=takeaways.get(strategy.id, ""),
                deals=sum(1 for e in exps if e.outcome and e.outcome.end_reason == "agreement"),
                total=len(exps),
            )
        )
    return Synthesis(headline=out.headline, insights=insights, strategies=summaries)


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------


def build_quiz(case: Case, out: QuizOut) -> Quiz:
    experiment_ids = {e.id for e in case.experiments}
    questions = []
    for q in out.questions:
        options = ["True", "False"] if q.kind == "true_false" else [o.strip() for o in q.options if o.strip()]
        if not (2 <= len(options) <= 5) or not (0 <= q.correct_index < len(options)):
            continue
        sources = []
        for s in q.sources:
            if s.type == "doc":
                doc = case.doc(s.doc_id)
                if doc is not None and s.quote.strip():
                    sources.append(SourceRef(type="doc", doc_id=s.doc_id, quote=s.quote.strip(), verified=quote_in_text(s.quote, doc.text)))
            elif s.experiment_id in experiment_ids:
                sources.append(SourceRef(type="sim", experiment_id=s.experiment_id, round=s.round or None))
        questions.append(
            QuizQuestion(
                id=f"q{len(questions) + 1}",
                kind=q.kind,
                topic=q.topic,
                prompt=q.prompt,
                options=options,
                correct_index=q.correct_index,
                explanation=q.explanation,
                sources=sources,
                retry=_retry(q.kind, q.prompt, q.retry_prompt, q.retry_options, q.retry_correct_index),
            )
        )
    return Quiz(questions=questions[:12])


def _retry(kind: str, prompt: str, retry_prompt: str, retry_options: list[str], correct_index: int) -> QuizRetry | None:
    """A usable second-try question, or None (the UI then asks the original again)."""
    options = ["True", "False"] if kind == "true_false" else [o.strip() for o in retry_options if o.strip()]
    retry_prompt = retry_prompt.strip()
    if not retry_prompt or retry_prompt.lower() == prompt.strip().lower():
        return None
    if not (2 <= len(options) <= 5) or not (0 <= correct_index < len(options)):
        return None
    if kind != "true_false":
        # Models tend to put the right answer first; shuffle so its position gives nothing away.
        order = list(range(len(options)))
        random.Random(retry_prompt).shuffle(order)
        options, correct_index = [options[i] for i in order], order.index(correct_index)
    return QuizRetry(prompt=retry_prompt, options=options, correct_index=correct_index)


def apply_quiz_retries(quiz: Quiz, out: QuizRetriesOut) -> int:
    """Attach retries written after the fact (for quizzes made before retries existed). Returns how many stuck."""
    by_id = {r.question_id: r for r in out.retries}
    added = 0
    for q in quiz.questions:
        r = by_id.get(q.id)
        if r is not None and (retry := _retry(q.kind, q.prompt, r.prompt, r.options, r.correct_index)):
            q.retry = retry
            added += 1
    return added


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------


def _name_index(case: Case) -> dict[str, str]:
    assert case.model is not None
    index = {p.name.strip().lower(): p.key for p in case.model.parties}
    index.update({s.name.strip().lower(): s.id for s in case.model.stakeholders})
    return index


def build_graph(case: Case, out: GraphOut) -> GraphState:
    model = case.model
    assert model is not None
    batna = {"p1": out.batna_strength_p1, "p2": out.batna_strength_p2}
    nodes: list[GraphNode] = []
    for party in model.parties:
        sign = -1.0 if party.key == "p1" else 1.0
        nodes.append(GraphNode(id=party.key, kind="principal", label=party.name, owner=party.key, size=1.0, leaning=sign))
        nodes.append(
            GraphNode(
                id=f"batna_{party.key}",
                kind="batna",
                label="Walk-away",
                owner=party.key,
                size=LEVEL_VALUE[batna[party.key]],
                leaning=sign,
                # The counterpart's alternative is always a guess.
                grounded=party.key == case.user_side and bool(party.batna),
                note=party.batna,
            )
        )
    for s in model.stakeholders:
        nodes.append(GraphNode(id=s.id, kind="stakeholder", label=s.name, size=s.power, leaning=s.leaning, note=s.description))
    splits = {sp.issue.strip().lower(): sp.likely_winner for sp in out.issue_splits}
    for issue in model.issues:
        winner = splits.get(issue.name.strip().lower(), "neutral")
        nodes.append(
            GraphNode(
                id=issue.id,
                kind="issue",
                label=issue.name,
                size=issue.importance,
                leaning=LEANING_VALUE[winner],
                grounded=False,
                note=issue.description,
            )
        )

    names = _name_index(case)
    edges: list[GraphEdge] = []
    seen: set[str] = set()
    for inf in out.influences:
        source, target = names.get(inf.source.strip().lower()), names.get(inf.target.strip().lower())
        edge_id = f"inf_{source}_{target}"
        if not source or not target or source == target or edge_id in seen:
            continue
        seen.add(edge_id)
        edges.append(GraphEdge(id=edge_id, kind="influence", source=source, target=target, strength=LEVEL_VALUE[inf.strength], grounded=inf.grounded))
    for pair in out.coalitions:
        if len(pair) != 2:
            continue
        a, b = names.get(pair[0].strip().lower()), names.get(pair[1].strip().lower())
        if not a or not b or a == b:
            continue
        a, b = sorted((a, b))
        edge_id = f"coa_{a}_{b}"
        if edge_id not in seen:
            seen.add(edge_id)
            edges.append(GraphEdge(id=edge_id, kind="coalition", source=a, target=b, strength=0.5, grounded=False))

    low, high = sorted((_clamp(out.counterpart_band_low), _clamp(out.counterpart_band_high)))
    deal = DealStrip(
        user_walkaway=_clamp(out.user_walkaway),
        counterpart_band=(low, high),
        predicted=_clamp(out.predicted_outcome),
        user_walkaway_label=out.user_walkaway_label,
        counterpart_band_label=out.counterpart_band_label,
        predicted_label=out.predicted_label,
    )
    return layout(GraphState(user_side=case.user_side, nodes=nodes, edges=edges, deal=deal))


# ---------------------------------------------------------------------------
# Strategy predictions
# ---------------------------------------------------------------------------


def build_prediction(case: Case, out: PredictionOut, experiment_ids: list[str], *, early_read: bool) -> Prediction:
    assert case.graph is not None
    baseline = case.graph
    node_ids = {n.id for n in baseline.nodes if n.kind in ("stakeholder", "issue", "batna")}

    changes: list[NodeChange] = []
    for c in out.changes[:6]:
        if c.node_id not in node_ids or (c.leaning_after is None and c.size_after is None):
            continue
        changes.append(
            NodeChange(
                node_id=c.node_id,
                leaning_after=LEANING_VALUE[c.leaning_after] if c.leaning_after else None,
                size_after=LEVEL_VALUE[c.size_after] if c.size_after else None,
                badge=c.badge,
                reason=c.reason,
            )
        )

    by_id = {c.node_id: c for c in changes}
    after_nodes = []
    for n in baseline.nodes:
        change = by_id.get(n.id)
        if change is None:
            after_nodes.append(n.model_copy())
            continue
        after_nodes.append(
            n.model_copy(
                update={
                    "leaning": change.leaning_after if change.leaning_after is not None else n.leaning,
                    "size": change.size_after if change.size_after is not None else n.size,
                    "grounded": False,
                }
            )
        )
    deal = baseline.deal.model_copy(
        update={"predicted": _clamp(out.predicted_outcome_after), "predicted_label": out.predicted_label_after}
    )
    after = layout(baseline.model_copy(update={"nodes": after_nodes, "deal": deal}))

    allowed = set(experiment_ids)
    citations = verify_citations(case, out.citations)
    _, _, confidence = _score_labels(case, out.sim_labels, out.doc_relation, citations, allowed=allowed, early_read=early_read)
    finished = [e for e in case.experiments if e.id in allowed and e.outcome]
    return Prediction(
        summary=out.summary,
        changes=changes,
        counter_arguments=[
            CounterArgument(text=c.text, experiment_id=c.experiment_id if c.experiment_id in allowed else None, round=c.round or None)
            for c in out.counter_arguments[:4]
        ],
        deals=sum(1 for e in finished if e.outcome and e.outcome.end_reason == "agreement"),
        total=len(finished),
        typical_terms=out.typical_terms,
        after=after,
        confidence=confidence,
    )

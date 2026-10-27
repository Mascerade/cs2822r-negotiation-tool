from __future__ import annotations

from app import demo_case
from app.case_builders import apply_analysis, apply_design, build_graph, build_prediction, build_quiz
from app.case_prompts import analyst_user_message
from app.case_schemas import (
    Case,
    CaseDocument,
    CitationOut,
    Experiment,
    NodeChangeOut,
    PredictionOut,
    QuizOut,
    QuizQuestionOut,
    SimLabelOut,
    SimOutcome,
    SourceRefOut,
)

TEXT = "You are the Harbor Master. The port closes at midnight and every ship must be logged before then."


def _analyzed_case() -> Case:
    case = Case(
        id="abc123",
        documents=[
            CaseDocument(id="d1", filename="brief.txt", text=TEXT, word_count=18, est_tokens=20),
            CaseDocument(id="d2", filename="news.txt", text="Storm expected on Friday.", word_count=4, est_tokens=5),
        ],
    )
    apply_analysis(case, demo_case.analyst("", analyst_user_message(case)))
    return case


def test_analysis_assigns_ids_and_numbers():
    case = _analyzed_case()
    assert case.model is not None
    assert [s.id for s in case.model.stakeholders] == ["s1", "s2", "s3", "s4"]
    assert all(0 <= s.power <= 1 and -1 <= s.leaning <= 1 for s in case.model.stakeholders)
    assert case.model.facts[0].importance == "high"  # sorted by importance


def test_citation_to_unknown_document_is_dropped():
    from app.case_builders import verify_citations

    case = _analyzed_case()
    citations = verify_citations(case, [CitationOut(doc_id="nope", quote="anything at all", stance="supports")])
    assert citations == []


def test_quiz_drops_invalid_questions_and_fixes_true_false_options():
    case = _analyzed_case()
    out = QuizOut(
        questions=[
            QuizQuestionOut(kind="true_false", topic="fact", prompt="p", options=["Yes", "No"], correct_index=0, explanation="e", sources=[]),
            QuizQuestionOut(kind="single_choice", topic="fact", prompt="bad", options=["a", "b", "c"], correct_index=5, explanation="e", sources=[]),
            QuizQuestionOut(
                kind="single_choice",
                topic="fact",
                prompt="ok",
                options=["a", "b", "c"],
                correct_index=2,
                explanation="e",
                sources=[
                    SourceRefOut(type="doc", doc_id="d1", quote="The port closes at midnight", experiment_id="", round=0),
                    SourceRefOut(type="sim", doc_id="", quote="", experiment_id="e99", round=1),
                ],
            ),
        ]
    )
    quiz = build_quiz(case, out)
    assert [q.prompt for q in quiz.questions] == ["p", "ok"]
    assert quiz.questions[0].options == ["True", "False"]
    assert [s.type for s in quiz.questions[1].sources] == ["doc"]  # unknown experiment dropped
    assert quiz.questions[1].sources[0].verified


def _explored_case() -> Case:
    case = _analyzed_case()
    apply_design(case, demo_case.designer("", ""))
    case.experiments = [
        Experiment(id="e1", strategy_id="st1", profile_id="c1", status="complete", outcome=SimOutcome(end_reason="agreement")),
        Experiment(id="e2", strategy_id="st1", profile_id="c2", status="complete", outcome=SimOutcome(end_reason="walk_away")),
    ]
    assert case.model is not None
    names = f"principal_1 is {case.model.party('p1').name}; principal_2 is {case.model.party('p2').name}."
    case.graph = build_graph(case, demo_case.graph("", names))
    return case


def test_graph_drops_unknown_names_and_keeps_known_ones():
    case = _explored_case()
    assert case.graph is not None
    edge_ids = {e.id for e in case.graph.edges}
    assert "inf_s1_p1" in edge_ids
    assert "coa_s2_s3" in edge_ids
    counterpart_batna = next(n for n in case.graph.nodes if n.id == "batna_p2")
    assert counterpart_batna.grounded is False


def test_prediction_ignores_unknown_nodes_and_scores_only_its_simulations():
    case = _explored_case()
    out = PredictionOut(
        summary="s",
        changes=[
            NodeChangeOut(node_id="s2", leaning_after="strong_p1", size_after=None, badge="b", reason="r"),
            NodeChangeOut(node_id="ghost", leaning_after="strong_p1", size_after=None, badge="b", reason="r"),
            NodeChangeOut(node_id="p2", leaning_after="strong_p1", size_after=None, badge="b", reason="r"),
        ],
        counter_arguments=[],
        typical_terms="t",
        predicted_outcome_after=1.7,
        predicted_label_after="l",
        sim_labels=[
            SimLabelOut(experiment_id="e1", label="supports"),
            SimLabelOut(experiment_id="e2", label="contradicts"),
            SimLabelOut(experiment_id="e7", label="supports"),
        ],
        doc_relation="none",
        citations=[],
    )
    prediction = build_prediction(case, out, ["e1", "e2"], early_read=True)
    assert [c.node_id for c in prediction.changes] == ["s2"]
    assert prediction.after.deal.predicted == 1.0
    assert (prediction.confidence.k, prediction.confidence.n) == (1, 2)
    assert prediction.confidence.early_read
    moved = next(n for n in prediction.after.nodes if n.id == "s2")
    assert moved.leaning == -0.9
    assert (prediction.deals, prediction.total) == (1, 2)

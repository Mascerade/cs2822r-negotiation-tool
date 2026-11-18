"""Prompt text for the v2 case pipeline: analysis, experiment design, synthesis, quiz, graph and strategy tests.

Every function here is pure: it renders case state into a system prompt or a user message.
"""

from __future__ import annotations

from .case_schemas import (
    Case,
    CaseDocument,
    CounterpartProfile,
    Experiment,
    GraphState,
    Quiz,
    Strategy,
)
from .schemas import Run


def _doc_block(doc: CaseDocument, *, with_owner: bool) -> str:
    owner = f' owner="{doc.owner}"' if with_owner else ""
    return f'<document id="{doc.id}" filename="{doc.filename}"{owner}>\n{doc.text.strip()}\n</document>'


def render_documents(docs: list[CaseDocument], *, with_owner: bool = True) -> str:
    if not docs:
        return "<documents>\n(none)\n</documents>"
    return "<documents>\n" + "\n\n".join(_doc_block(d, with_owner=with_owner) for d in docs) + "\n</documents>"


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- (none stated)"


def _leaning_text(case: Case, leaning: float) -> str:
    assert case.model is not None
    p1, p2 = case.model.party("p1").name, case.model.party("p2").name
    if abs(leaning) < 0.2:
        return f"neutral between {p1} and {p2}"
    who = p1 if leaning < 0 else p2
    return f"{'strongly with' if abs(leaning) > 0.6 else 'leans toward'} {who}"


def render_case_model(case: Case, *, include_facts: bool = True) -> str:
    """A compact plain-text view of the case model for downstream prompts."""
    model = case.model
    assert model is not None
    me, them = model.party(case.user_side), model.party(case.counterpart_side)
    lines = [
        f"Case: {model.title}",
        f"Situation: {model.summary}",
        "",
        f"The user will negotiate as {me.name} ({me.description}).",
        f"Their interests:\n{_bullets(me.interests)}",
        f"Their red lines:\n{_bullets(me.red_lines)}",
        f"Their BATNA: {me.batna or '(unclear)'}",
        "",
        f"The counterpart is {them.name} ({them.description}).",
        f"What is known or inferred about their interests:\n{_bullets(them.interests)}",
        f"Inferred red lines:\n{_bullets(them.red_lines)}",
        f"Inferred BATNA: {them.batna or '(unclear)'}",
        f"Unknowns about the counterpart:\n{_bullets(them.unknowns)}",
        "",
        "Other stakeholders:",
    ]
    for s in model.stakeholders:
        lines.append(f"- {s.name} [{s.id}]: {s.description} Power {s.power:.1f}, {_leaning_text(case, s.leaning)}.")
    lines.append("")
    lines.append("Issues:")
    for i in model.issues:
        lines.append(f"- {i.name} [{i.id}]: {i.description}")
    if include_facts and model.facts:
        lines.append("")
        lines.append("Fact ledger:")
        for f in model.facts:
            lines.append(f"- [{f.id}] ({f.status}, {f.importance} importance) {f.statement}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Analyst
# ---------------------------------------------------------------------------

ANALYST_SYSTEM = """You are a senior negotiation analyst. Someone is preparing for a real two-party negotiation and has handed you every document they have. Read all of it and build a precise case model they can rely on.

How to work:
- Identify exactly two principals: the two parties who will sit across the table. Everyone else is a stakeholder.
- Decide whose perspective the private materials are written for (role cards often say "You are..."). That person is preparing. Usually only their private brief is present, and the other principal's private information is unknown.
- Label each document: private to one principal (for example a role card or a restricted internal memo addressed to them) or shared (public background, news, social media, official letters both would see).
- Build a fact ledger of the 12 to 25 claims that matter most for the negotiation: numbers, rules, deadlines, resources, constraints, and the rumors circulating in the materials. Materials like these are often full of exaggeration and misinformation, so label each fact honestly:
  - established: official or consistent across independent sources
  - single_source: only one source says it
  - disputed: sources give conflicting versions (cite both sides, using stance 'refutes' for the conflicting one)
  - debunked: a rumor that another source credibly refutes (cite the rumor and the refutation)
- Every citation quote must be copied verbatim from the cited document: a short phrase or sentence, never a paraphrase. Use the document's id attribute.
- For the principal whose private brief is missing, infer interests, red lines and BATNA from the shared materials, and list the important unknowns.
- Pick 2 to 6 stakeholders who can actually affect the outcome, and 2 to 4 issues that will be negotiated.
- Write plainly. No jargon.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def analyst_user_message(case: Case) -> str:
    return (
        "Here are all the materials. Build the case model.\n\n"
        + render_documents(case.documents, with_owner=False)
    )


# ---------------------------------------------------------------------------
# Brief (optional chat before exploring)
# ---------------------------------------------------------------------------


def brief_system(case: Case) -> str:
    return f"""You are the experiment designer for a negotiation-prep tool. Before running a batch of simulated negotiations, you are chatting briefly with the user, who will negotiate for real. Your goal is to hear their own ideas, worries and constraints so the experiments test what they care about.

Keep replies to one or two short sentences. Acknowledge what they said in concrete terms and, if useful, ask at most one focused question. Do not lecture or list options.

{render_case_model(case, include_facts=False)}"""


def brief_user_message(case: Case) -> str:
    convo = "\n".join(f"{'User' if m.role == 'user' else 'You'}: {m.text}" for m in case.brief)
    return f"Conversation so far:\n{convo}\n\nReply to the user's latest message."


def render_brief(case: Case) -> str:
    said = [m.text for m in case.brief if m.role == "user"]
    return "\n".join(f"- {s}" for s in said) if said else "(The user gave no input; design on your own.)"


# ---------------------------------------------------------------------------
# Experiment designer
# ---------------------------------------------------------------------------

DESIGNER_SYSTEM = """You design experiments for a negotiation-prep tool. A batch of AI-vs-AI simulated negotiations will run in parallel: one agent plays the user's side with a given strategy, the other plays the counterpart under a given hypothesis about their hidden brief. The goal is exploration: surface what works, what backfires, which objections come up and where the creative openings are.

Counterpart profiles:
- The user does not have the counterpart's private brief, so we sample it. Write 3 or 4 genuinely different, plausible hypotheses about what the counterpart privately wants, fears and will not accept, and what their alternative is.
- Ground each one in the shared materials (say which in 'basis'). Rate plausibility honestly.

Strategies for the user's side:
- Write 4 to 6 strategies that differ in kind, not just in tone. Cover a range such as: interest-based problem solving, a firm anchor, a creative package that satisfies the user's red lines in an unexpected way, bringing in a stakeholder or coalition first, and deliberate concession sequencing.
- Every strategy must respect the user's stated red lines. Creativity means finding room inside them, not breaking them.
- If the user shared ideas, turn at least one of them into a strategy.
- Moves must be concrete enough that an agent can act on them at the table.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def designer_user_message(case: Case) -> str:
    return (
        f"{render_case_model(case)}\n\n"
        f"What the user told you before exploring:\n{render_brief(case)}\n\n"
        "Design the counterpart profiles and the strategies."
    )


# ---------------------------------------------------------------------------
# Simulation briefs (fed into the v1 engine through the adapter)
# ---------------------------------------------------------------------------


def strategy_brief(strategy: Strategy) -> str:
    moves = _bullets(strategy.moves)
    return (
        f"Your approach for this session: {strategy.name}.\n{strategy.summary}\n"
        f"Concrete moves to make:\n{moves}\n"
        "Follow this approach faithfully, adapting to what the counterpart says. Stay within your red lines."
    )


def profile_brief(profile: CounterpartProfile) -> str:
    return (
        f"Your private situation: {profile.summary}\n"
        f"Your priorities:\n{_bullets(profile.priorities)}\n"
        f"Your red lines:\n{_bullets(profile.red_lines)}\n"
        f"Your alternative if there is no deal: {profile.batna or '(not specified)'}\n"
        f"Your negotiating style: {profile.style or '(your own)'}"
    )


# ---------------------------------------------------------------------------
# Synthesizer
# ---------------------------------------------------------------------------


def render_run(run: Run, *, max_chars: int = 700) -> str:
    names = {k: v.name for k, v in run.setup.roles.items()}
    lines: list[str] = []
    for entry in run.transcript:
        if entry.kind != "message":
            continue
        text = entry.text.strip().replace("\n", " ")
        if len(text) > max_chars:
            text = text[:max_chars] + "..."
        move = ""
        if entry.action and entry.action.valid:
            move = f" [{entry.action.type}{': ' + entry.action.deal_terms.strip() if entry.action.deal_terms else ''}]"
        lines.append(f"R{entry.round} {names[entry.role]}: {text}{move}")
    for role, debrief in run.debriefs.items():
        red = "; ".join(f"{r.red_line} ({r.source}, {'held' if r.held else 'broken'})" for r in debrief.red_lines)
        lines.append(
            f"Debrief from {names[role]}: optimizing for: {debrief.priorities_and_reasoning} | moved by: "
            f"{debrief.what_moved_me} | red lines: {red} | withheld: {'; '.join(debrief.concessions_considered_but_withheld)}"
        )
    return "\n".join(lines)


def _experiment_header(case: Case, exp: Experiment) -> str:
    strategy = next(s for s in case.strategies if s.id == exp.strategy_id)
    profile = next(p for p in case.profiles if p.id == exp.profile_id)
    outcome = exp.outcome
    result = "did not finish"
    if outcome:
        result = outcome.end_reason + (f" ({outcome.agreement_terms})" if outcome.agreement_terms else "")
    return (
        f'<experiment id="{exp.id}" strategy="{strategy.name}" counterpart_profile="{profile.label}" '
        f'outcome="{result}" rounds="{outcome.rounds if outcome else 0}">'
    )


def render_experiments(case: Case, runs: dict[str, Run], experiment_ids: list[str] | None = None) -> str:
    blocks = []
    for exp in case.experiments:
        if experiment_ids is not None and exp.id not in experiment_ids:
            continue
        run = runs.get(exp.run_id or "")
        body = render_run(run) if run else "(no transcript)"
        blocks.append(f"{_experiment_header(case, exp)}\n{body}\n</experiment>")
    return "\n\n".join(blocks)


def render_designs(case: Case) -> str:
    lines = ["Counterpart profiles:"]
    for p in case.profiles:
        lines.append(f"- {p.label} [{p.id}] ({p.plausibility} plausibility): {p.summary}")
    lines.append("Strategies:")
    for s in case.strategies:
        lines.append(f"- {s.name} [{s.id}]: {s.summary} Hypothesis: {s.hypothesis}")
    return "\n".join(lines)


SYNTHESIZER_SYSTEM = """You synthesize a batch of simulated negotiations into insights for someone about to negotiate for real. Write everything for the user's side.

Insight kinds:
- works: an approach or argument that moved the counterpart
- counter_argument: an objection the user should expect, and ideally how it was answered
- leverage: something the user holds that matters more than they might think
- risk: a trap, a backfire, or a red line that came under pressure
- find_out: information that would change the picture and should be obtained beforehand

Rules:
- 8 to 12 insights. Prefer specific, surprising, actionable points over generic negotiation advice.
- For every insight, label every experiment: supports (it happened or held there), contradicts (the opposite happened), or not_testable (the experiment never touched it). Be strict: only label supports when the transcript shows it.
- Say how the documents relate to each insight and cite verbatim quotes when they back it. Use the document ids from the case materials.
- Do not output any confidence numbers; they are computed from your labels.
- Write one takeaway per strategy.
- Never write experiment ids (e1, e2, ...) in any text field; sources are linked separately. Say "in most runs" or name the strategy instead.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def synthesizer_user_message(case: Case, runs: dict[str, Run]) -> str:
    return (
        f"{render_case_model(case)}\n\n{render_designs(case)}\n\n"
        f"Simulation results:\n\n{render_experiments(case, runs)}\n\n"
        f"Documents you may cite:\n{render_documents(case.documents)}"
    )


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------

QUIZ_SYSTEM = """You write a short quiz for someone about to negotiate for real. They may not have read the materials or the simulations, so the quiz is how they learn what matters. A wrong answer is fine: the explanation teaches.

Rules:
- 8 to 12 questions, most important first. Only true_false (options exactly ["True", "False"]) or single_choice (3 or 4 options, one correct).
- Mix topics: key facts, the most dangerous rumors in the materials and the truth about them, what the counterpart probably cares about, the strongest insights and objections from the simulations, and important unknowns.
- Make wrong options plausible. Never make the answer guessable from the wording.
- The explanation is one sentence: why the answer is right, and what to do with it at the table.
- Give at least one source per question: a document (verbatim quote with its id) or a simulation (experiment id and round).
- Never write experiment ids (e1, e2, ...) in any text field; sources are linked separately. Say "in most runs" or name the strategy instead.
- Every question also gets a retry: the same point asked a different way, for someone who got it wrong and has just read the explanation. Change the angle, not only the words (ask for the consequence, the reverse case, or apply it to a situation), and use new options, so remembering the first answer's position doesn't help. A true_false retry may flip which answer is right.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


QUIZ_RETRY_SYSTEM = """You add a second-try question to each question of an existing negotiation-prep quiz. The user got the original wrong and has just read its explanation.

For each question, write the same point asked a different way. Change the angle, not only the words: ask for the consequence, the reverse case, or apply it to a situation at the table. Use new options, so remembering where the first answer sat doesn't help. Keep the question's kind: true_false stays true_false with options exactly ["True", "False"] (which one is right may flip); single_choice gets 3 or 4 options, exactly one correct, wrong ones plausible. Base every answer on the original question, its correct answer and its explanation; add no new facts. Never write experiment ids.

Write tight: short plain words. Respect every word limit in the output schema."""


def quiz_retry_user_message(quiz: Quiz) -> str:
    return "Questions:\n" + "\n".join(
        f"- id {q.id} ({q.kind}): {q.prompt} | Options: {' / '.join(q.options)} | Correct: {q.options[q.correct_index]} | Why: {q.explanation}"
        for q in quiz.questions
    )


def quiz_user_message(case: Case) -> str:
    assert case.synthesis is not None
    insights = "\n".join(
        f"- ({i.kind}, confidence {i.confidence.band}) {i.statement} Supported by: {', '.join(i.supporting) or 'none'}"
        for i in case.synthesis.insights
    )
    exps = "\n".join(_experiment_header(case, e) for e in case.experiments)
    return (
        f"{render_case_model(case)}\n\nSimulation insights:\n{insights}\n\nExperiments:\n{exps}\n\n"
        f"Documents:\n{render_documents(case.documents)}"
    )


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

GRAPH_SYSTEM = """You map the power structure of a negotiation for a visual map the user will read at a glance.

- influences: directed links where one actor can sway another (a stakeholder pressuring a principal, a principal depending on a stakeholder). Only the links that matter, 3 to 10.
- coalitions: pairs predicted to act together based on the simulations. Often none.
- issue_splits: for each issue, which principal is predicted to get their way.
- BATNA strength for each principal.
- The deal strip: a line from 0 (the user's ideal outcome) to 1 (the counterpart's ideal). Place the user's walk-away point, the band where the counterpart's walk-away probably lies, and the predicted outcome. Labels are at most six words.
- Use names exactly as listed. Mark a link grounded only if the documents show it.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def graph_user_message(case: Case) -> str:
    assert case.synthesis is not None and case.model is not None
    p1, p2 = case.model.party("p1"), case.model.party("p2")
    insights = "\n".join(f"- {i.statement}" for i in case.synthesis.insights)
    outcomes = "\n".join(_experiment_header(case, e) for e in case.experiments)
    return (
        f"{render_case_model(case, include_facts=False)}\n\n"
        f"principal_1 is {p1.name}; principal_2 is {p2.name}. strong_p1/lean_p1 mean toward {p1.name}.\n\n"
        f"Simulation headline: {case.synthesis.headline}\nInsights:\n{insights}\n\nOutcomes:\n{outcomes}"
    )


# ---------------------------------------------------------------------------
# Strategy tests
# ---------------------------------------------------------------------------

MATCHER_SYSTEM = """You decide whether a strategy the user wants to test has effectively been simulated already.

Compare the user's idea with each experiment's strategy. An experiment matches only if it shares the idea's core moves (what the user would actually put on the table and how), not just its tone or goal. Restate the user's idea as a strategy with concrete moves that respect their red lines.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def matcher_user_message(case: Case, text: str) -> str:
    lines = []
    for exp in case.experiments:
        if exp.status != "complete":
            continue
        s = next(st for st in case.strategies if st.id == exp.strategy_id)
        lines.append(f"- {exp.id}: {s.name}. {s.summary} Moves: {'; '.join(s.moves)}")
    return (
        f"{render_case_model(case, include_facts=False)}\n\nExperiments already run:\n"
        + ("\n".join(lines) or "(none)")
        + f"\n\nThe user's idea:\n{text}"
    )


PREDICTOR_SYSTEM = """You predict how a strategy changes a negotiation, using simulations of that strategy as evidence.

You get the current map (nodes with ids, how they lean and how big they are) and the simulations. Report:
- summary: one sentence.
- changes: only nodes whose leaning or size actually shifts because of this strategy. Leaning uses strong_p1 to strong_p2; size uses low/medium/high. Each change gets a badge of at most five words and a short reason grounded in the simulations.
- counter_arguments: the main objections the counterpart raised, with the experiment id and round.
- typical_terms and the new predicted outcome on the 0 (user's ideal) to 1 (counterpart's ideal) line.
- sim_labels: for each simulation, whether it supports the claim that this strategy improves the user's outcome.
- doc_relation and verbatim citations if the documents bear on it.
Do not output confidence numbers.
- Never write experiment ids (e1, e2, ...) in any text field; sources are linked separately. Say "in most runs" or name the strategy instead.

Write tight: short plain words, no filler, no hedging. Respect every word limit in the output schema; the user reads this on a phone between meetings."""


def render_graph(case: Case, graph: GraphState) -> str:
    assert case.model is not None
    lines = []
    for n in graph.nodes:
        lines.append(f"- {n.id} ({n.kind}) {n.label}: size {n.size:.2f}, {_leaning_text(case, n.leaning)}")
    for e in graph.edges:
        lines.append(f"- edge {e.id}: {e.kind} {e.source} -> {e.target} (strength {e.strength:.2f})")
    lines.append(f"- deal: predicted outcome at {graph.deal.predicted:.2f} ({graph.deal.predicted_label})")
    return "\n".join(lines)


def predictor_user_message(case: Case, strategy: Strategy, runs: dict[str, Run], experiment_ids: list[str]) -> str:
    assert case.graph is not None and case.model is not None
    p1, p2 = case.model.party("p1"), case.model.party("p2")
    return (
        f"{render_case_model(case, include_facts=False)}\n\n"
        f"p1 is {p1.name}; p2 is {p2.name}.\n\n"
        f"Current map:\n{render_graph(case, case.graph)}\n\n"
        f"The strategy: {strategy.name}. {strategy.summary} Moves: {'; '.join(strategy.moves)}\n\n"
        f"Simulations of this strategy:\n\n{render_experiments(case, runs, experiment_ids)}\n\n"
        f"Documents you may cite:\n{render_documents(case.documents)}"
    )

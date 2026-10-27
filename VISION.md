# NegotiAItor v2: product vision

This document defines what we are building. `IMPLEMENTATION_PLAN.md` says how and in what order. `PLAN.md` is the original v1 brief and is superseded by this file where they disagree.

## The one-sentence product

Drop in everything you have about a negotiation, and NegotiAItor explores it with many AI simulations, teaches you what matters through a short quiz, and lets you test your own strategies on a live map of the players.

## Who it is for, and the regular workflow

The user is about to negotiate in person. They have a pile of materials (a role brief, background documents, news, chats, official letters) and little time. They usually hold only **their own side's private information plus shared background**. The counterpart's private brief, red lines and alternatives are unknown and have to be inferred.

The regular workflow needs no intervention:

1. Drag the whole folder onto the page.
2. Confirm which side you play (the app has already guessed).
3. Wait while simulations run (they can be watched, but don't have to be).
4. Take the quiz.
5. Try strategies on the map.

Watching a single simulation, pausing it or whispering a coach note to one side remains possible, but it is an advanced path, never a required step.

## Design philosophy

Apple and Notion are the references: minimal, clean, obvious.

- **One primary action per screen.** Everything else is secondary, collapsed, or absent.
- **The app does the work.** Never ask the user for something the documents already say (who the parties are, who has which document, red lines). Infer it, show it briefly, let the user correct it with one tap.
- **Quiet visual language.** System font stack, generous whitespace, a neutral gray palette with one accent, soft shadows, 12px radii, no borders where spacing will do, sentence-case labels.
- **Progressive disclosure.** Numbers of simulations, rounds, costs and model details live behind an "Advanced" affordance.
- **Every claim has a source.** Any fact, insight or prediction can be traced to a document passage or a simulation turn with one click.
- **Motion explains change.** Animation is used only to show what moved (the graph morph, progress), never as decoration.

## The three steps

### Step 1: Explore

**Upload.** The home screen is one large drop canvas: files or whole folders (.docx, .pdf, .txt, .md). No forms.

**Understand.** A case analyst (Sonnet) reads everything and produces a case model:

- **The two principals**, and which one the materials are written for. That is the default "you". The user confirms or switches with one tap. We support exactly two principals for now; other actors become stakeholders.
- **Document classification**: private to the user's side, or shared. If a document clearly belongs to the counterpart, it is marked as theirs.
- **A fact ledger**: atomic claims, each with a verbatim quote from its source document and a status:
  - *established*: official or consistent across independent sources
  - *single source*
  - *disputed*: sources conflict, and both sides are shown
  - *debunked*: a rumor that another source credibly refutes

  Real case packets are full of rumor and inconsistent numbers, so this distinction matters.
- **Stakeholders** (2 to 6 beyond the principals), with their interests, power and leaning.
- **Issues** on the table (2 to 4).
- **Your side**: interests, red lines (given or inferred), BATNA.
- **The counterpart**: what is known publicly, and an explicit list of unknowns.

The user sees a single "Here's what I understood" screen: the two parties, the side they play, and a few lines per section, all collapsible. The primary button is "Start exploring". Mistakes can be fixed inline, but the expected path is one click.

**Optional brief.** Before exploring, the user can talk to the experiment designer by typing or speaking (browser speech recognition). It is a short exchange about any ideas, worries or constraints they already have. This input steers the experiment design. Skipping it is the default.

**Design experiments.** An experiment designer (Sonnet) produces:

- **Counterpart profiles**: 3 to 4 plausible hypotheses about the counterpart's hidden brief (priorities, red lines, BATNA, style), each with a rationale grounded in the shared materials. This is how we deal with missing information: we sample it rather than pretend to know it.
- **Strategies for your side**: diverse and creative approaches. For example: interest-based problem solving, a firm anchor, a creative package that meets your red lines in an unexpected way, coalition-first (bring in a stakeholder), concession sequencing, and whatever the user's brief suggested.
- **The experiment matrix**: N pairings of strategy and counterpart profile (default 8, adjustable from 4 to 16 under Advanced). It is chosen for coverage: every profile is met at least twice, every strategy at least once. Each experiment states the hypothesis it tests.

**Simulate.** All experiments run in parallel, two Haiku agents per experiment, using the existing turn-based engine. Formal moves still go through the `negotiation_action` tool, and each agent sees only its own material. Your agent gets your side's documents plus the strategy directive. The counterpart agent gets the shared documents plus the profile as its private brief. Each simulation ends with private debriefs from both agents. The screen shows a calm grid of simulation tiles with live status and outcome. Clicking a tile opens the familiar chat view, where the user can pause or coach.

**Synthesize.** Once the simulations finish, a synthesizer (Sonnet) reads the case model, the experiment designs, the transcripts and the debriefs. It produces:

- **Insights**, typed as one of:
  - what works
  - counter-arguments to expect
  - leverage you have
  - risks and traps
  - what to find out before the real negotiation

  For each insight, every simulation is labeled as *supports*, *contradicts* or *not testable*, and citations into the documents are attached where relevant.
- **A per-strategy outcome table**: deal or no deal, and typical terms.

Confidence is computed in code from those labels (see below), not asserted by the model.

### Step 2: Learn

The user will be the one at the table, and they probably haven't read the materials or the simulations. The quiz makes sure the most important points are in their head.

- **Format: true/false and single-answer multiple choice only.** No free text.
- **Length**: about 8 to 12 questions, ordered by importance.
- **Content**, generated by Sonnet from the fact ledger and the insights:
  - the facts that matter most
  - the most dangerous rumors in the materials, and the truth about them
  - what the counterpart probably cares about
  - the highest-confidence insights and counter-arguments
  - the key unknowns
- **After each answer**: right or wrong, the correct answer, a two-sentence explanation, and source chips that open the document passage or the simulation turn.
- **Never blocking.** A wrong answer simply teaches. At the end, a short summary lists what they knew and offers to review the missed questions.

The UI is one question per card, large type, keyboard friendly.

### Step 3: Strategize

**The map.** A read-only graph of the negotiation, designed for a novice to read at a glance:

- **Nodes**
  - *Principals*: You on the left, Counterpart on the right.
  - *Stakeholders*: 2 to 6, above and below the center line.
  - *Issues*: 2 to 4 chips on the center line.
  - *BATNA*: a small satellite on each principal.
- **Encoding**
  - Horizontal position: for stakeholders, how much they lean toward you or the counterpart; for issues, which side is predicted to win.
  - Size: a stakeholder's power, an issue's importance, a BATNA's strength.
  - Color repeats the leaning: muted blue toward you, gray neutral, muted amber toward the counterpart.
- **Edges**: directed *influence* (thickness is strength), and a thin undirected *coalition* edge when simulations predict an alliance.
- **Solid vs dashed**: solid means the user's documents support it; dashed means it was inferred from simulations. The counterpart's BATNA is always dashed.
- **Deal strip**: below the graph, a single horizontal strip with your walk-away point, the estimated counterpart walk-away band, and a dot for the predicted outcome.
- **Deliberately left out**: physics layouts, which reshuffle and make before/after comparisons unreadable; edge labels on the canvas; interests as nodes; more than about 12 nodes; and any editing by the user.

Positions are computed deterministically from attributes, so the same state always looks the same.

**Testing a strategy.** One text box at the bottom: "What would you try?" Suggestion chips come from the insights. When the user submits:

1. **Match.** Compare the strategy with the experiments already run. If it is substantially the same as one or more of them, reuse those simulations and answer at once.
2. **Otherwise simulate.** Run 3 new simulations of the strategy against the most plausible counterpart profiles and show an "early read". Unless the user stops it, keep going with more simulations against the remaining profiles, up to 6 in total, refining the prediction as they land.
3. **Predict.** Sonnet compares the baseline map with the new results and produces:
   - a graph delta: which nodes and edges change, and why
   - the main counter-arguments, quoted from the simulations
   - the outcome distribution
   - a confidence score from the same formula

**Showing the change.** A 600 to 800 ms morph from before to after, with a Before/After toggle to replay it.

- Changed elements stay at full opacity with a short delta badge (for example, "Mayor: opposed to neutral"). Unchanged elements fade back. Each moved node leaves a faint ghost at its old position.
- The outcome dot slides along the deal strip.
- A side panel lists up to three "what changed" bullets, the counter-arguments, the outcome and the confidence.
- Tested strategies stay in a list so the user can flip between them.

## Confidence: how it is computed and why

The model labels evidence, and code does the arithmetic. This keeps the score auditable and stable.

For an insight or a prediction:

- **k** = number of simulations labeled *supports*; **n** = number labeled *supports* or *contradicts* (that is, where it was testable).
- **S = (k + 1) / (n + 2)**: the Laplace (Beta(1,1)) estimate of the support rate. It starts as if one simulation agreed and one disagreed, so small samples are pulled toward 50%. 2/2 is not treated as certainty.
- **D** = distinct counterpart profiles among the supporting simulations ÷ counterpart profiles in the case. Because the counterpart's brief is unknown, a conclusion that holds against only one guess about them is weaker than one that holds across several.
- **E_sim = 0.8 × S × (0.5 + 0.5 × D)**, and 0 when n = 0. Simulations alone can never exceed 80, because agreement between runs of the same model partly reflects shared model bias, not truth.
- **E_doc** = 0.5 if the insight cites a passage that code has verified to exist in the user's documents, 0.25 if only its premise is cited, otherwise 0. Citations are verified by fuzzy-matching the quoted text against the extracted document text; an unverifiable quote earns nothing.
- **Confidence = round(100 × (1 − (1 − E_sim) × (1 − E_doc)))**. Simulations and documents are treated as independent lines of evidence: each removes part of the doubt the other leaves.
- If the documents contradict an insight, it is flagged as "conflicts with your materials" and not scored.

**Bands**: below 40 Low, 40 to 69 Medium, 70 and above High. Simulations alone reach High only when they are nearly unanimous across diverse profiles.

**Worked examples** (8 simulations, 4 profiles):

| Case | Simulations only | With a verified document citation |
|---|---|---|
| 3 of 8 support, across 2 profiles | 24 | 62 |
| 2 of 2 testable support, 2 profiles | 45 | 73 |
| 6 of 8 support, all 4 profiles | 56 | 78 |
| 8 of 8 support, all 4 profiles | 72 | 86 |
| Documents only | n/a | 50 |

A strategy test with only 3 new simulations is labeled "early read" until more evidence is in.

The UI shows the band and the number. A small "why" popover shows k of n, the profiles covered, and the citation, in plain words.

Facts in the ledger are not scored this way. They carry their source status (established, single source, disputed, debunked) instead.

## What stays from v1

- FastAPI backend, React + TypeScript + SASS CSS modules with BEM.
- The turn-based negotiation engine: SSE event log, the append-only message lists that keep the prompt cache hitting, the `negotiation_action` tool, private debriefs, pause/coach/resume.
- Providers (the Harvard Bedrock gateway by default, or Anthropic direct), per-call cost accounting, demo mode and the scripted fake LLM for tests.
- Document text extraction.

## What goes away

The v1 setup form (manual roles, three-column document board, red-line fields), single-run-as-the-product, and the per-run Sonnet observer report. A single simulation's chat view survives as a drill-down inside a case.

## Reference case

Our test packet is a humanitarian negotiation: a government officer negotiating with a town mayor. It has a two-document private brief for one side and about 26 shared documents, including news, social media, residents' group chats, official protocols and an NGO list. It is full of conflicting numbers and rumors, and the counterpart's brief is not available. The case materials are not ours to publish, so they must never be committed (keep them in the git-ignored `negotiation-docs/`).

## Cost guardrails

The estimated cost is shown before exploring and before each strategy test. Rough targets with the default settings: Step 1 around $1 to $1.50 (eight simulations of six rounds plus Sonnet analysis and synthesis), the quiz and the map a few cents each, and each new strategy test around $0.30 to $0.60. Demo mode and the fake LLM cost nothing and cover every step.

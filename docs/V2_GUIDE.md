# NegotiAItor v2: how it works

This is the record of the v2 redesign: what the product does, how each part works, why it was built that way, and what is still open. `VISION.md` is the product definition. This guide describes what was actually built on branch `redesign/three-step`.

## In one paragraph

The user drops every document they have about a negotiation onto one page. Sonnet reads it all and works out the two sides, which side the user is on, what's true and what's rumor, who else matters, and what's on the table. The app then runs a batch of Haiku-vs-Haiku simulations in parallel. Each one pairs a strategy for the user with one guess about the other side's hidden brief. Sonnet synthesizes the transcripts into insights, and code scores each insight's confidence. Next comes a short quiz on what matters most. The last step is a map of the players: the user types a strategy and sees how the map would change, backed by past or new simulations.

## What the user sees, and what happens behind it

| Screen | What the user does | What the system does |
|---|---|---|
| **Home** | Drags files or a whole folder onto the drop area. | Extracts text from .docx, .pdf, .txt and .md, skips anything else and reports it, creates a case, and starts the analysis. |
| **Reading your materials** | Waits about a minute. | One Sonnet call builds the case model (see "Analysis" below). |
| **Here's what I understood** | Checks the two sides. Optionally taps "I'm actually X", opens details, or chats about their own ideas (typed or spoken). Presses **Start exploring**. | Shows the case model with every section collapsed, an estimate of the cost of exploring, and an "Adjust" control for the number of simulations and rounds. |
| **Playing it out** | Waits, or opens any tile to watch, pause, or whisper a coach note. | Designs the experiments, then runs them in parallel, 4 at a time by default. |
| **What the simulations say** | Reads the headline and the insights, and opens sources. | Sonnet synthesizes; code scores. The quiz and the map are generated in the background. |
| **Learn** | Answers 8 to 12 questions; a wrong answer shows the right one with sources. | Answers are stored on the case. The quiz never blocks the next step. |
| **Strategize** | Reads the map and types a strategy to test. | Reuses matching simulations, or runs 3 new ones (an early read) and then up to 6, and predicts how the map changes. |

Every fact, insight and quiz explanation links to its source: either a document passage, which opens in a side sheet with the quote highlighted, or a simulation, which opens its transcript.

## Architecture

```
frontend (React, Vite)                       backend (FastAPI)
  HomePage ── POST /api/cases ──────────────► routes/cases.py
  CasePage ◄─ GET /api/cases/{id}            │
           ◄─ SSE /api/cases/{id}/events ◄── CaseController (case_engine.py)
  SimPage  ◄─ GET + SSE /api/runs/{id} ◄──┐    ├─ LLM.structured()  → Sonnet: analysis, design,
                                          │    │                       synthesis, quiz, map, match, predict
                                          │    ├─ case_builders.py   → verify, assign ids, score
                                          │    └─ RunRegistry.create → RunController (engine.py, v1)
                                          └──────────────────────────── each simulation is a v1 run
```

- **A case is the top-level object.** It is one JSON file (`data/cases/{id}.json`) holding the documents, the case model, the brief chat, the counterpart profiles, the strategies, the experiments, the synthesis, the quiz, the map, the strategy tests and the costs.
- **Simulations are ordinary v1 runs** (`data/runs/{id}.json`), tagged with `case_id` and `experiment_id`. Because of this, the v1 engine, its SSE stream, pause, coach notes and debriefs all work unchanged in the drill-down view.
- **Live updates.** The controller appends events to an in-memory log. The frontend hook `useCase` treats each event as a cue to refetch the case, and coalesces bursts. Round progress is patched in directly so the tiles move smoothly.
- **One LLM method.** Every Sonnet call goes through `LLM.structured(system, user, OutputModel)`. The real client, the demo client and the test fake all implement it, so the pipeline code doesn't know which one it is talking to.

### Backend modules (`backend/app/`)

| File | Role |
|---|---|
| `case_engine.py` | `CaseController`: the state machine and every task (analysis, exploration, quiz/map, strategy tests, stop, retry). `CaseRegistry`: loads cases on demand and recovers cases interrupted by a restart. |
| `case_schemas.py` | All v2 types. The `*Out` models are what Sonnet returns; everything else is what we store. |
| `case_prompts.py` | Every v2 prompt, as pure functions of case state. |
| `case_builders.py` | Turns `*Out` objects into stored state: verifies citations, assigns ids, drops unknown references, maps labels to numbers, scores confidence, builds the map and its "after" state. |
| `experiments.py` | The experiment matrix, the adapter from an experiment to a v1 `RunSetup`, and cost estimates. |
| `confidence.py`, `citations.py`, `graph_layout.py` | Pure functions with full unit tests. |
| `demo_case.py` | Canned structured outputs, shared by demo mode and the test fake. |
| `engine.py`, `prompts.py`, `llm.py` | The v1 negotiation engine, now with an `analyze=False` mode and `structured()`. |

### Frontend (`frontend/src/`)

- **Pages**: `HomePage`, `CasePage` (the three steps behind a segmented control), and `SimPage` (one simulation).
- **Steps**:
  - `ExploreStep` switches on the case status between the loader, `CaseReview`, the progress grid and `ExploreResults`.
  - `LearnStep` is the quiz.
  - `StrategizeStep` holds the map, the composer and the prediction panel.
- **Building blocks**: `NegotiationMap` (plain SVG), `DealStrip`, `ConfidenceBadge`, `SourceChip` with `DocumentSheet`, `SimGrid`, `BriefChat` (voice through the browser's Web Speech API), `DropCanvas` (files and folders), `Disclosure`, `PhaseLoader` and `StepNav`.
- **Design**: tokens live in `styles/_tokens.scss`. The look is neutral grays with one blue accent; the user's side is muted blue and the counterpart muted amber. It uses the platform font and pill buttons, puts one primary action on each screen, and hides advanced options behind "Adjust".

## The pipeline, step by step

### Analysis

A single Sonnet call (high effort) reads every document, each tagged with an id, and returns:

- the two principals and whose perspective the private materials are written for (the default "you");
- each document labeled as private to one side or shared, with its kind (role brief, official, news, social media, chat, reference);
- 12 to 25 **facts**, each with a status:
  - *established*: official, or consistent across independent sources
  - *single source*
  - *disputed*: sources conflict
  - *debunked*: a rumor another source refutes
- 2 to 6 stakeholders with power and leaning, and 2 to 4 issues;
- for each side: interests, red lines and BATNA. For the side whose brief is missing, these are inferred, and the important **unknowns** are listed.

The model returns labels ("high", "lean_p1"), which code maps to numbers. **Every citation is checked:** `citations.py` looks for the quoted words in the cited document, allowing for case, whitespace, punctuation and small wording slips, and marks the result `verified`. A quote that isn't in the document earns no trust and shows "quote not found".

Switching sides needs no new analysis, because both sides' views are stored.

### Experiment design

A Sonnet call writes:

- **3 or 4 counterpart profiles**: plausible, genuinely different guesses about the other side's hidden brief, each grounded in the shared materials and rated for plausibility. This is how missing information is handled: it is sampled, not assumed.
- **4 to 6 strategies** for the user that differ in kind (interest-based, firm anchor, a creative package inside the red lines, coalition-first, concession sequencing), plus at least one taken from the user's own ideas if they gave any.

**Code picks the matrix** (`build_matrix`): a balanced greedy choice of N (strategy, profile) pairs. Every profile is met at least twice, every strategy at least once, and no pair repeats while N ≤ strategies × profiles. Who opens alternates, so the advantage of opening doesn't masquerade as a strategy effect.

### Simulations

`build_run_setup` turns each experiment into a v1 `RunSetup`:

- **Role a is always the user**: their private documents, the shared documents, their red lines, and the strategy as a private brief.
- **Role b is the counterpart**: the shared documents plus the profile as its private brief.
- A test checks that the counterpart never sees the user's private documents or strategy, and that the user never sees the profile.

The runs execute in parallel under a semaphore (`NEGOTIAITOR_SIM_CONCURRENCY`, default 4). They keep the private debriefs but skip the v1 per-run observer. One failed simulation doesn't sink the batch. "Stop and use what's done" stops the rest and synthesizes what finished.

### Synthesis and confidence

Sonnet reads the case model, the designs, every transcript and every debrief, and returns 8 to 14 insights of five kinds: what works, objections to expect, your leverage, risks, and what to find out first. For every insight it labels **each simulation** as supports, contradicts or not testable, and says how the documents relate (supported, premise, none, contradicted), with quotes.

**The model never outputs a number.** `confidence.py` computes the score:

- `S = (k+1)/(n+2)` is the support rate, shrunk toward 50% for small samples.
- `D` is the share of counterpart profiles covered by the supporting simulations.
- `E_sim = 0.8 × S × (0.5 + 0.5·D)`. Simulations alone cap at 80, because agreement between runs of the same model partly reflects shared bias.
- `E_doc` is 0.5 for a verified supporting quote and 0.25 if only the premise is cited.
- `score = 100 × (1 − (1−E_sim)(1−E_doc))`. An insight the documents contradict is flagged instead of scored.
- The bands are Low (under 40), Medium (40 to 69) and High (70 or more).

Clicking a badge explains the score in words, for example "Held in 5 of 5 simulations where it came up, across 2 of 3 guesses about the counterpart. Your materials back it directly." `VISION.md` gives the reasoning and worked examples, and the tests reproduce them exactly.

### Quiz

After the synthesis, Sonnet writes 8 to 12 questions: true/false or single choice only. They cover key facts, dangerous rumors and the truth about them, what the counterpart cares about, the strongest insights, and the unknowns. Code then:

- forces true/false options to exactly "True" and "False";
- drops questions with an invalid answer index;
- verifies document quotes and drops references to unknown simulations.

Answers are stored, and re-answering replaces the earlier answer. The summary lists the misses and offers to review them.

### Map

Sonnet labels influence links, coalitions, which side each issue is likely to go to, BATNA strengths, and the deal strip (walk-away points and the predicted outcome on a 0 to 1 line). Code builds the nodes from the case model and **lays them out deterministically** (`graph_layout.py`):

- The user is on the left and the counterpart on the right; their walk-away nodes sit below them.
- Issues sit on the center line, positioned by which side is likely to win them.
- Stakeholders alternate above and below, so they never change rows, and are positioned by leaning.
- Size shows power or importance. A dashed outline means the element is inferred rather than in the documents; the counterpart's walk-away is always dashed.

There are no physics, so the same state always draws the same way. The frontend renders it as plain SVG and scales it to fit. On phones the map keeps a readable size and scrolls sideways inside its card.

### Strategy tests

1. **Match.** Sonnet compares the idea with the experiments already run and restates it as a strategy. If it shares their core moves, those simulations are reused and nothing new runs.
2. **Otherwise simulate.** It runs 3 new simulations against the most plausible profiles, predicts, and shows an **early read**. Unless the user stops it, it runs 3 more, up to 6, and predicts again. "Stop here" keeps the early read.
3. **Predict.** Sonnet reports which nodes shift and why, the objections (with the simulation and round), the typical terms and the new deal position, and labels each simulation for "this improves your outcome". Code drops changes to unknown or principal nodes, builds the "after" map, and scores confidence with the same formula.

The UI morphs the map from now to "with your strategy" over about 750 ms. Changed nodes get a short badge, a faint ghost marks where a moved node was, unchanged nodes fade, and the deal dot slides. A toggle replays the comparison, and earlier tests stay one click away.

## Guardrails

- **Sources are checked, not trusted:** quotes are verified against the documents, and unknown document, experiment or node ids are dropped.
- **Information stays private:** the adapter keeps each side's material on its own side (tested).
- **Spending is visible:** there is an estimate before exploring, and a running total sits in the top bar.
- **Failures are recoverable:** "Try again" re-runs a failed analysis, or returns to the review screen after a failed exploration. Failed quiz or map generation has its own retry.
- **Restarts are handled:** a case loaded after a server restart, with work marked in progress, is moved to an error state instead of hanging.
- **Case materials stay out of git:** `negotiation-docs/` is git-ignored.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/cases` (multipart `files`) | Create a case from files and start the analysis. |
| `GET /api/cases`, `GET /api/cases/{id}`, `DELETE /api/cases/{id}` | List, read, delete (deleting removes the case's simulations too). |
| `GET /api/cases/{id}/events` | SSE stream: `case_updated`, `sim_progress`, `cost`, `warning`, `error`. |
| `POST /api/cases/{id}/side` | Switch which side the user plays (only before exploring). |
| `POST /api/cases/{id}/brief` | One turn of the optional ideas chat. |
| `GET /api/cases/{id}/estimate?n_sims=&max_rounds=` | Estimated cost of exploring and of a strategy test. |
| `POST /api/cases/{id}/explore`, `POST .../explore/stop` | Start exploring; stop and synthesize what finished. |
| `POST /api/cases/{id}/retry`, `POST .../prepare` | Recover from an error; regenerate a missing quiz or map. |
| `POST /api/cases/{id}/quiz/answers` | Record an answer. |
| `POST /api/cases/{id}/strategies`, `POST .../strategies/{tid}/stop` | Test a strategy; stop it. |
| `GET /api/runs/{id}`, `GET .../events`, `POST .../pause`, `.../resume`, `.../stop`, `.../notes` | One simulation (v1 routes, unchanged). |

## Demo mode and tests

`NEGOTIAITOR_DEMO=1` swaps in canned outputs that read real document and experiment ids from their prompts. A demo case therefore goes through the real citation checks, scoring and layout, and every screen can be exercised for free. Demo negotiations end in varied ways (a deal, a late deal, a walkout, no deal), so a batch looks like a batch. Demo text is marked "(Demo)".

The backend has 109 tests, all on a scripted fake LLM with no network:

- **Pure modules:** citation matching, every confidence example in `VISION.md`, matrix coverage, layout determinism and bounds, and the information isolation in the adapter.
- **Builders:** unknown ids are dropped, quiz options are repaired, and prediction scoring only counts the strategy's own simulations.
- **The whole API:**
  - upload and analysis, side switching, the brief chat and estimates;
  - exploring with the concurrency cap, a failing simulation, and stopping;
  - the quiz;
  - strategy tests: reuse, the early read at 3 then 6, and stopping;
  - deletion, listing, retry and restart recovery;
  - regressions from the code review (see below).

The frontend passes `tsc -b`, `vite build` and `oxlint` with no warnings, and every frontend commit was checked to build on its own. The whole flow was clicked through in the browser in demo mode: upload, review, document sheet, exploring with live tiles, a simulation transcript, results with the confidence popover, the quiz to its summary, and the map with a strategy test, early read, final read and the before/after toggle. It was checked at desktop and phone widths.

### Independent code review

A separate reviewer read the full diff and found eight real bugs. Three were confirmed by running them. All eight are fixed, with regression tests where the backend could test them:

1. A simulation stopped by hand in the chat view counted as finished evidence. It is now marked "stopped" and left out.
2. Deleting a case while its quiz or map was still being written let the file reappear. Deleting now waits until nothing can still write.
3. The cost estimate returned 500 for out-of-range settings. It now validates them (422).
4. After a server restart, the browser's event stream resumed from an id the new process had never issued, so updates were lost. Event ids now carry a per-process epoch, and an unknown epoch replays from the start.
5. Failed simulations could push a strategy test past 6 runs, and a finished test could stay labeled "early read". The test now counts attempted runs, and "early" means the last target wasn't reached.
6. A slow response for a previous case could blank the case on screen. Stale responses are now dropped.
7. The morph could flash the "after" state for one frame, and could skip animating when the early read was replaced by the final one. Both are fixed.
8. A failed ideas-chat call left a dangling message and returned a raw 500. Nothing is recorded until the reply arrives, and failures return a readable 502.

While verifying, one dev-only issue showed up: with `--reload`, uvicorn waited forever for the open event stream before reloading. The run command now includes `--timeout-graceful-shutdown 2`.

## Decisions that differ from the plan

- **Plain SVG instead of `@xyflow/react` and `motion`.** The layout is fixed and read-only with about 20 nodes, so a library would add dependencies without adding capability. A 30-line tween does the morph.
- **Quiz and map backends landed with the exploration engine** rather than in separate stages, because they share the controller. Their UIs came in their own commits.
- **Added a `retry` action**, so a transient API failure never strands a case.
- **Removed `/api/documents` and the v1 setup UI.** The v1 engine and run routes stay, because every simulation runs on them. `POST /api/runs` remains as a tested engine entry point.

## Not done or not verified yet

- **No real API run yet.** There is no `api-key.json` on this machine, so everything was verified in demo mode and with the fake. The first real run on the reference case (about $1 to $1.50) is the next step, followed by prompt tuning based on what it shows: diversity of strategies, quality of the fact ledger, and quiz relevance. `IMPLEMENTATION_PLAN.md` stays until then.
- **Harvard gateway behavior for the new calls is untested live.** The case calls use Sonnet 4.6 with structured outputs and adaptive thinking, the same pattern as the v1 observer that was tested on the gateway in September.
- **Single user, local only.** There are no accounts, and event logs live in memory, so a server restart interrupts work in progress (it is detected and surfaced).
- **Voice input** depends on browser support (Chrome and Safari); the mic button hides where it isn't supported.
- **No dark mode.**

## Change log

All work is on branch `redesign/three-step`, in small commits:

1. **Plan:** ignore case materials; VISION.md; the implementation plan.
2. **Backend foundations:** schemas, citation verification, the case store, `LLM.structured()`, prompts, confidence, matrix/adapter/estimates, map layout.
3. **Backend pipeline:** builders, the engine's skip-observer mode, demo and fake support, the case engine and routes, retry.
4. **Frontend:** tokens, API client and hook, building blocks, Explore, Learn, Strategize, the switch to the new flow, the map spacing fix.
5. **Cleanup:** removed the v1 upload endpoint; updated the docs.
6. **Review fixes:** the eight bugs above, plus a smaller minimum map width.

`git log --oneline 2b7da75..redesign/three-step` lists each commit with its reason.

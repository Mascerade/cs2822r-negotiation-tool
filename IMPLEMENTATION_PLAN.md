# Implementation plan: NegotiAItor v2

Builds the product described in `VISION.md`, on branch `redesign/three-step`. The backend for each step lands before its UI, so every stage is testable on its own. Commits are small and frequent: one coherent change each, tests passing, never a single large drop.

Conventions for every stage:

- Backend tests use the scripted `FakeLLM`; demo mode covers every new call so the UI can be exercised for free.
- Any real API run is announced with its estimated cost first.
- New shared types go into `backend/app/case_schemas.py` and are mirrored in `frontend/src/api/caseTypes.ts`.
- Case materials stay in the git-ignored `negotiation-docs/`.

## Architecture decisions

These apply across stages.

- **A case is the top-level object.** Each case is a directory `data/cases/{id}/`: `case.json` holds materials, case model, experiments, synthesis, quiz, graph and strategy tests; `runs/` holds one JSON file per simulation, using the existing `RunStore`.
- **Simulations are ordinary v1 runs.** An adapter turns (case model, strategy, counterpart profile) into a `RunSetup`:
  - role `a` is always the user, with the user's private documents plus the shared ones, and the strategy in its brief;
  - role `b` is the counterpart, with the shared documents plus the profile as its private brief.

  `RunController` gains an `analyze=False` mode that keeps the debriefs and skips the per-run observer. Sim controllers are registered in the existing `RunRegistry`, so the `/api/runs/{id}` routes (events, pause, resume, notes) keep working for the drill-down view.
- **`CaseController`** mirrors `RunController`: phases as an asyncio task, an append-only event log, SSE replay from `Last-Event-ID`. Parallel simulations run under an `asyncio.Semaphore` (config `SIM_CONCURRENCY`, default 4) so the gateway is not flooded.
- **One structured-call method on the `LLM` protocol**: `structured(system, user, output_format, max_tokens) -> (parsed, usage)`, using the observer model (Sonnet) with streaming and `get_final_message`. Every analyst, designer, synthesizer, quiz, graph, matcher and predictor call goes through it. `FakeLLM` and `DemoLLM` dispatch on `output_format` to return scripted objects.
- **Code decides, the model labels.** The experiment matrix, confidence scores, citation verification and graph layout are deterministic Python and unit-tested. The model never outputs a confidence number or a coordinate.
- **Graph layout lives in the backend** (`graph_layout.py`). It computes normalized coordinates in [0, 1] from node attributes; the frontend only scales and animates them. This keeps the layout testable with pytest without adding a frontend test runner.
- **Frontend**: React Router routes
  - `/`: home (drop canvas and recent cases)
  - `/cases/:id`: the three steps behind a segmented control
  - `/cases/:id/sims/:runId`: the existing chat view, restyled

  The map is plain SVG with a small tween hook for the before/after morph. (The original plan named `@xyflow/react` and `motion`; with a fixed, read-only layout of about 20 nodes they would have added dependencies without adding capability.) Voice input uses the browser's Web Speech API and the mic button is hidden where it isn't supported, so no new backend dependency is needed.

## Stage 1: Case foundation (backend)

**Goal**: Upload a folder and get back a case model: principals, the guessed user side, document classification, a verified fact ledger, stakeholders, issues, and both sides' known and unknown information.

**Success criteria**:
- `POST /api/cases` with multipart files creates a case, extracts the text and starts the analysis.
- `GET /api/cases/{id}/events` streams the phases.
- `GET /api/cases/{id}` returns the case model.
- `POST /api/cases/{id}/side` switches the user's side and re-derives the side-dependent fields without a new analysis call where possible.
- Fact quotes are checked against the document text and each fact carries `quote_verified`.
- Demo mode returns a plausible case model.

**Tests**:
- `test_citations.py`:
  - an exact quote verifies
  - a quote that differs only in whitespace, case or smart quotes verifies
  - a paraphrase does not verify
  - a quote attributed to the wrong document does not verify
- `test_case_store.py`: round-trips, list, delete.
- `test_case_api.py` (FakeLLM):
  - upload creates a case whose status reaches `ready_to_explore`
  - unsupported files are reported, not fatal
  - switching side swaps which documents count as private
- `test_case_prompts.py`: the analyst prompt includes every document with its id.

**Commits**: case schemas; case store; citation verification; `structured()` on the LLM protocol plus fake and demo; analyst prompt and the analysis phase; case routes and SSE; side switch.

**Status**: Complete. Also added `POST /api/cases/{id}/retry` so a failed analysis or exploration can be retried without a restart.

## Stage 2: Exploration engine (backend)

**Goal**: From a case model, design experiments, run N simulations in parallel and synthesize scored insights.

**Success criteria**:
- `POST /api/cases/{id}/brief` holds a short designer conversation (optional).
- `POST /api/cases/{id}/explore {n_sims, max_rounds}` runs design, then simulation, then synthesis, with live events per simulation.
- The matrix covers every profile at least twice and every strategy at least once, with no duplicate pairs while N ≤ strategies × profiles.
- The insights carry k, n, the supporting profiles, verified citations and a computed confidence.
- The pre-run cost estimate is exposed.

**Tests**:
- `test_confidence.py`:
  - reproduces every worked example in `VISION.md` exactly
  - n = 0 with no citation scores 0
  - a document contradiction yields `flagged`, not a score
- `test_matrix.py`: coverage and no duplicates across several (N, S, P) combinations; deterministic for the same input.
- `test_adapter.py`:
  - the counterpart agent never sees the user's private documents or the strategy
  - the user agent never sees the counterpart profile
  - the existing append-only prefix test still passes for adapted setups
- `test_explore.py` (FakeLLM):
  - all N sims finish
  - the concurrency never exceeds the semaphore
  - one failing simulation is reported and the synthesis still runs on the rest
  - stopping the exploration cancels the queued sims

**Commits**: confidence module; experiment matrix; designer prompt and phase; run adapter and `analyze=False`; parallel runner; synthesizer prompt and phase with the scoring hookup; brief chat; cost estimate.

**Status**: Complete.

## Stage 3: Step 1 UI (Explore)

**Goal**: The new look and the whole Explore step, end to end in demo mode.

**Success criteria**:
- New design tokens: system font stack, neutral grays, one accent, 12px radii, soft shadows.
- **Home**: one drop canvas accepting files and folders, plus the recent cases.
- **Review screen**: the parties, a one-tap side switch, collapsible sections and a single "Start exploring" button. Advanced options (number of sims, rounds, estimated cost) sit behind a disclosure.
- **Brief**: an optional chat with a mic button.
- **Explore**: a grid of simulation tiles with live status. A tile opens the restyled chat view, where pause and coach still work.
- **Results**: facts grouped by status, and insights by type, each with a confidence badge and a "why" popover. Every source chip opens the passage or the turn.
- The v1 setup page, document board and history sidebar are removed.
- `npm run build` and `npm run lint` are clean.

**Tests**: build and lint. Browser verification in demo mode: drop files, confirm the side, explore, open a tile, pause and resume, read the results. Screenshots go in the stage notes.

**Commits**: tokens and global styles; case API client and `useCase` SSE hook; app shell and routes; drop canvas; review screen; brief chat and mic; explore grid; sim drill-down restyle; results view; remove v1 setup UI.

**Status**: Complete. Verified in the browser in demo mode, at desktop and phone widths. The v1 `/api/documents` endpoint was removed too.

## Stage 4: Step 2 (Learn)

**Goal**: A quiz generated automatically after the synthesis.

**Success criteria**:
- After the synthesis, the quiz is generated in the background (8 to 12 questions, true/false or single choice).
- Every question has the correct answer, an explanation and source references whose quotes are verified.
- The answers are stored on the case.
- **UI**: one card per question; right or wrong is shown with the correct answer, the explanation and source chips; an end summary offers to review the missed questions; nothing blocks Step 3.

**Tests**:
- `test_quiz.py`:
  - the schema allows only `true_false` and `single_choice`
  - the correct index is within the options
  - answers persist
  - questions on debunked rumors are kept when the ledger has any
- Browser verification of the whole quiz flow in demo mode.

**Commits**: quiz schema and prompt; generation phase and routes; answer recording; quiz card UI; summary and review.

**Status**: Complete. Quiz generation and answer recording landed with the Stage 2 engine; the UI is verified in demo mode.

## Stage 5: Step 3 (Strategize)

**Goal**: A read-only negotiation map and a strategy tester that predicts how the map changes.

**Success criteria**:
- A baseline graph (principals, stakeholders, issues, BATNA satellites, influence and coalition edges, deal strip) is generated after the synthesis.
- `graph_layout.py` produces deterministic normalized positions.
- `POST /api/cases/{id}/strategies {text}`:
  - matches the strategy against past experiments and reuses them when they share its core moves
  - otherwise runs new sims against the most plausible profiles: an early read at 3, continuing to 6 unless stopped
  - predicts the graph delta, counter-arguments, outcome distribution and confidence
- **UI**:
  - the map renders as read-only SVG
  - a 600 to 800 ms morph with a Before/After toggle; delta badges, ghosts for moved nodes, the sliding outcome dot
  - a side panel with the changes, counter-arguments and confidence
  - a history of tested strategies, and suggestion chips

**Tests**:
- `test_graph_layout.py`:
  - the same input gives the same output
  - the principals sit at fixed x
  - stakeholder x follows alignment
  - nodes don't overlap at the maximum node count
  - positions stay in [0, 1]
- `test_strategy.py` (FakeLLM):
  - a matching strategy reuses sims and starts no new ones
  - a novel strategy starts 3, then continues to 6
  - stop halts the continuation
  - a delta that references an unknown node is rejected
- Browser verification of the morph and the panel in demo mode.

**Commits**: graph schema and prompt; layout module; baseline generation; matcher; strategy runner; predictor; map component; morph and toggle; side panel and history.

**Status**: Complete. Backend landed with the Stage 2 engine; the map, morph and panel are verified in demo mode.

## Stage 6: Hardening and handoff

**Goal**: The reference case works on the real API and the docs are current.

**Success criteria**:
- One full real run on the reference case (Harvard gateway), with the cost announced first. Prompts are tuned for diversity of strategies, quality of the fact ledger, and quiz relevance.
- `README.md` and `CLAUDE.md` describe v2.
- Dead v1 code is removed.
- This file is deleted once every stage is complete.

**Tests**: the full backend suite, frontend build and lint, and a manual end-to-end walkthrough on the reference case.

**Status**: In progress. Docs are updated and dead v1 code removed. Still to do: the first real run on the reference case, which needs `api-key.json`, and prompt tuning from what that run shows. Delete this file after that.

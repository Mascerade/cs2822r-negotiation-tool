# NegotiAItor v2

How the redesign on branch `redesign/three-step` works. Product intent: `VISION.md`.

## The flow

Three steps, in order. A step opens only when the previous one is done, and the server enforces it (`stage` on the case, `POST /advance`).

| Step | The user | Behind it |
|---|---|---|
| **1 Explore** | Drops files, checks You vs Them, presses Start. | Sonnet reads everything; code picks a matrix of strategies × guesses about the other side; Haiku pairs negotiate in parallel; Sonnet synthesizes; code scores. "What we tested" shows every run as a strategy × counterpart grid; each strategy opens an evidence card whose "Can say" and "Can't say" lines are written by code from the counts (`lib/evidence.ts`). |
| **2 Learn** | Answers 8 to 12 true/false or multiple-choice questions, then reviews the misses: reads why, then answers the same point asked a new way. | Quiz written from facts and insights, each question with a reworded retry (options shuffled in code). The first pass is the score; the summary shows first try, fixed on review, still to learn. Continue unlocks after the last first-pass answer. |
| **3 Strategize** | Types a move, reads the verdict. | Reuses matching runs, or runs 3 new ones (early read), then up to 6, and predicts how the map shifts. "What this rests on" lists those runs with the same can/can't-say card. |

Finished steps can be revisited from the stepper. Future steps can't be opened.

## Design rules

- One focal point and one primary button per screen.
- Numbers and icons over sentences; details live in a side sheet.
- Models write short: word limits sit in the structured-output schema (insight 14 words, quiz explanation 1 sentence).
- Neutral white, black primary buttons, blue accent; you are blue, they are amber.

## Architecture

```
React ── /api/cases ──► CaseController (case_engine.py) ──► LLM.structured()  Sonnet calls
      ◄─ SSE events ──           │                       ──► case_builders.py  verify, id, score
      ── /api/runs ──► RunController (engine.py, v1)  ◄──── each simulation is a v1 run
```

- **Case**: one JSON file with documents, case model, experiments, synthesis, quiz, map and strategy tests.
- **Simulations** are v1 runs tagged with the case, so the transcript view, pause and coach notes still work.
- **Live updates**: an event log per case. The UI refetches on each event; ids carry a per-process epoch so a reconnect after a restart replays everything.

| Backend file | Role |
|---|---|
| `case_engine.py` | State machine: analysis, exploration, quiz and map, strategy tests, stage, stop, retry, restart recovery. |
| `case_prompts.py` / `case_schemas.py` | Prompts; `*Out` = what Sonnet returns (labels), the rest = stored (numbers). |
| `case_builders.py` | Verifies quotes, drops unknown ids, maps labels to numbers, builds the map. |
| `experiments.py` | Matrix, adapter to v1 `RunSetup`, cost estimates. |
| `confidence.py`, `citations.py`, `graph_layout.py` | Pure, fully tested. |
| `demo_case.py` | Canned outputs for demo mode and tests. |

Frontend: `pages/` (Home, Case, Sim), one component per step (`ExploreStep`, `LearnStep`, `StrategizeStep`), and shared pieces (`Stepper`, `Sheet`, `ConfidenceMeter`, `NegotiationMap`, `DealStrip`, `SimGrid`, `IdeaInput`).

## Key mechanisms

**Missing information.** The user usually lacks the other side's brief. Sonnet writes 3 or 4 plausible versions of it, and every strategy is run against several of them.

**Matrix.** Code picks N pairs so every version of them is met at least twice and every strategy at least once. Who opens alternates.

**Privacy between agents.** Your agent gets your private docs plus the strategy. Theirs gets the shared docs plus one version of their brief. A test checks neither leaks.

**Confidence.** The model labels each run as supports, contradicts or not testable; code scores:

- `S = (k+1)/(n+2)`: the support rate, shrunk for small samples.
- `D` = share of their versions covered.
- `E_sim = 0.8 × S × (0.5 + 0.5·D)`: runs alone cap at 80.
- `E_doc` = 0.5 for a verified quote, 0.25 if only the premise is backed.
- `score = 100 × (1 − (1−E_sim)(1−E_doc))`.
- Contradicted by your documents means flagged, not scored.

The UI shows five bars; tap for the reason. Worked examples are in `VISION.md` and tested.

**Quotes.** Every cited quote is checked against the document text (tolerating case, spacing and small slips). Unverified quotes earn nothing and say so.

**Map.** A fixed layout computed in code: you on the left, them on the right, issues on the center line, players above and below; position shows leaning, size shows power, dashed means inferred. No physics, so before/after compares cleanly. The UI morphs between the two in about 750 ms.

**Strategy tests.** Matching runs are reused. Otherwise 3 runs give an early read, then up to 6 unless stopped. Failed runs count toward the cap.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/cases` | Upload files, start analysis |
| `GET/DELETE /api/cases/{id}`, `GET /api/cases` | Read, delete, list |
| `GET .../events` | SSE |
| `POST .../side`, `.../brief`, `GET .../estimate` | Switch side, optional idea chat, cost |
| `POST .../explore`, `.../explore/stop` | Run step 1 |
| `POST .../advance` | Next step (gated) |
| `POST .../quiz/answers` | Answer (Learn and later). `attempt: 2` is the second try on a missed question, kept apart from the first. |
| `POST .../strategies`, `.../strategies/{tid}/stop` | Test a move (Strategize only) |
| `POST .../retry`, `.../prepare`, `.../explore/retry-failed` | Recover from errors; rerun only failed simulations |
| `/api/runs/{id}` (+ events, pause, resume, stop, notes) | One simulation |

## Verification

- **Backend:** 110 tests on a fake LLM (no network), covering every module, the whole API, the gated flow, and regressions from an independent code review (8 bugs found and fixed).
- **Frontend:** `tsc`, `vite build` and `oxlint` are clean, and every commit builds on its own.
- **Browser:** the full flow was walked in demo mode at desktop and phone widths.
- **Dev note:** run uvicorn with `--timeout-graceful-shutdown 2`, or `--reload` hangs on open event streams.

## First real run

The Border Authority packet (28 documents) on the Anthropic API:

- **Cost:** $3.05 in total. The full run was $1.78, and $1.27 went to rerunning 4 simulations.
- **Results:** 25 facts, all with verified quotes. Outcomes were 5 deals and 3 no-deals.
- **What it exposed, all fixed:**
  - API calls stalling for 10 minutes. Calls now time out after 3 minutes and retry, and a "Retry failed" action reruns only the failed simulations.
  - A counterpart-labeled document hidden from your own agent. The other side's documents are now visible to both agents.
  - The host's `ANTHROPIC_BASE_URL` hijacking requests.

## Open

- **New Sonnet calls untested on the Harvard gateway.** They use the same pattern as the v1 observer, which was tested there.
- **Single user, local.** A restart interrupts work in progress; the app detects it and offers retry.
- **Voice input** depends on browser support. No dark mode.

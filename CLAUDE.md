# CLAUDE.md

NegotiAItor helps someone prepare for a real two-party negotiation in three steps: Explore (Sonnet reads the user's materials, then many Haiku-vs-Haiku simulations try strategies against sampled guesses about the counterpart), Learn (a quiz), and Strategize (a read-only map plus strategy tests). `VISION.md` defines the product, `docs/V2_GUIDE.md` explains how it works, `README.md` covers setup. `PLAN.md` is the original v1 brief. `docs/MODEL_STUDY.md` explains which models run by default. Inside Claude Code, unset `ANTHROPIC_BASE_URL` before starting the backend.

## Hard rules

- **Never read `api-key.json`** (no `cat`, Read, grep, or printing its contents or the key). Code may load it through `config.load_api_key()`. When a script needs the key, go through that function and never print the value.
- `negotiation-docs/` holds case materials that may not be ours to share. Don't commit them.
- Lean toward asking the user questions when a decision is theirs to make.
- Any run against the real API costs money (on the 28-document reference case with the default models: exploring with 8 simulations is about $0.55, a strategy test about $0.25; the old Haiku 4.5 setup was about four times that). Say so before starting one, and prefer the fake LLM or demo mode.

## Commands

Python lives in the `cs2822r` conda env where available, otherwise in `backend/.venv` (Python 3.12).

```bash
# Backend, run from backend/
python -m pytest                                   # scripted FakeLLM, no network
uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 2   # real API; the timeout stops reloads hanging on open SSE streams
NEGOTIAITOR_DEMO=1 uvicorn app.main:app --port 8000  # canned responses, no key, no cost

# Frontend, run from frontend/
npm run dev      # :5173, proxies /api to :8000
npm run build    # tsc -b + vite build
npm run lint     # oxlint; keep it warning-free
```

## Backend layout (`backend/app/`)

v2 case pipeline:

- `case_engine.py`: `CaseController` runs everything for one case (analysis, exploration, quiz and map generation, strategy tests) as asyncio tasks with an append-only event log for SSE, like `RunController`. `CaseRegistry` loads cases on demand.
- `case_schemas.py`: `*Out` models are what Sonnet returns (categorical labels); the rest is what we store (numbers computed in code). `frontend/src/api/caseTypes.ts` mirrors the stored models by hand.
- `case_prompts.py`: all v2 prompt text. `case_builders.py` turns `*Out` objects into stored state: verifies citations, assigns ids, drops unknown references, scores confidence.
- `experiments.py`: the experiment matrix, the adapter from (strategy, profile) to a v1 `RunSetup`, and cost estimates. `confidence.py`, `citations.py` and `graph_layout.py` are pure and fully tested.
- `demo_case.py`: canned structured outputs shared by demo mode and the test fake.
- `routes/cases.py`: `/api/cases`. Simulations are ordinary runs, so `/api/runs/{id}` serves the drill-down.

The v1 engine, which every simulation runs on:

- `engine.py`: `RunController` runs one negotiation as an asyncio task and appends every state change to an event log. SSE clients replay that log from `Last-Event-ID`. `RunRegistry` builds a new LLM client for each run.
- `prompts.py`: all prompt text.
- `llm.py`: the `LLM` protocol plus `AnthropicLLM` (the only code that calls the API) and `HarvardBedrockClient`. `demo_llm.py` and `tests/fakes.py` implement the same protocol.
- `costs.py`: prices every call from its `usage`. Prices are in `config.PRICING`; `canonical_model()` maps Bedrock IDs onto them.
- `schemas.py` defines the shared types; `frontend/src/api/types.ts` mirrors it by hand. Update both together, and update the event reducer in `frontend/src/api/useRun.ts` when you add an event type.

## Invariants that are easy to break

- **Code decides, the model labels.** Sonnet never outputs a confidence number, a coordinate or the experiment matrix. It labels evidence (supports / contradicts / not testable, how the documents relate); `confidence.py` turns that into the score defined in `VISION.md`, and `test_confidence.py` pins the worked examples.
- **The adapter keeps each side's information private.** In `build_run_setup`, role `a` is always the user (their private docs plus the strategy) and role `b` the counterpart (shared docs plus the profile). `test_experiments.py` checks neither leaks.

- **Negotiator message lists must stay append-only.** `negotiator_messages()` has to produce, for turn N+1, an exact extension of turn N's list; otherwise the prompt cache stops hitting. Don't put per-turn state (timestamps, the "current" proposal) into earlier messages. A test enforces this: `test_message_prefix_is_stable_between_turns`.
- **Each agent sees only its own material.** It gets its private docs, the shared docs, and coach notes addressed to it. The observer sees everything. Thinking blocks are replayed only to the agent that produced them, and they're required alongside its tool calls because the negotiator thinks (a fixed budget on Haiku 4.5, adaptive with an effort level on newer models; see `negotiator_thinking()`).
- **Formal moves only happen through the `negotiation_action` tool.** The engine validates each one: accepting when nothing is on the table is marked `valid=False`.

## Harvard gateway quirks (provider `harvard`)

These were tested live on 2026-09-30:

- Sonnet 5.5 returns 403. Sonnet 5 rejects `output_config.format` and `strict` tools. That's why the observer uses `us.anthropic.claude-sonnet-4-6`.
- Top-level `cache_control` is rejected. Use block-level breakpoints (`_cache_conversation`).
- No server-side `fallbacks`/betas.
- Needs `anthropic[bedrock]` (botocore) to decode streams.
- Use `us.` model IDs so processing stays in the US.

## Frontend conventions

- React + TypeScript + SASS **CSS modules** with **BEM** names. Each component has its own folder with `Component.tsx` and `Component.module.scss`. Access classes as `styles['block__element--modifier']` and combine them with `cx()`.
- Shared tokens and mixins live in `src/styles/_tokens.scss` and `_mixins.scss`; pull them in with `@use`. No Tailwind, no `!important`, and no deprecated Sass color functions (use `sass:color`).
- Visual language: quiet and minimal (Apple / Notion). The user's side is muted blue, the counterpart muted amber, neutral is gray, and there is one accent for actions. The platform's own font, generous whitespace, one primary action per screen. Labels use sentence case, never all caps.
- The map is plain SVG drawn from the backend's normalized layout (`graph_layout.py`); `lib/useTween.ts` animates the before/after morph. No graph library.

## Git

- Work on feature branches, never directly on `main`.
- Commit messages explain the *why*, and end with the `Co-Authored-By` line.

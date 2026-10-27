# CLAUDE.md

NegotiAItor: two Haiku agents negotiate from the user's case documents, then a Sonnet observer analyzes the run for the role the user will play. `PLAN.md` holds the original brief; `README.md` covers setup and providers.

**v2 redesign in progress** on branch `redesign/three-step`: `VISION.md` defines the product (Explore, Learn, Strategize) and `IMPLEMENTATION_PLAN.md` tracks the stages. Where they conflict with the v1 notes below, they win.

## Hard rules

- **Never read `api-key.json`** (no `cat`, Read, grep, or printing its contents or the key). Code may load it through `config.load_api_key()`. When a script needs the key, go through that function and never print the value.
- `negotiation-docs/` holds case materials that may not be ours to share. Don't commit them.
- Lean toward asking the user questions when a decision is theirs to make.
- Any run against the real API costs money (about $0.30 for 3 rounds). Say so before starting one, and prefer the fake LLM or demo mode.

## Commands

Python lives in the `cs2822r` conda env (`/Users/kojo/miniconda3/envs/cs2822r/bin/python`).

```bash
# Backend, run from backend/
python -m pytest                                   # scripted FakeLLM, no network
uvicorn app.main:app --reload --port 8000          # real API (NEGOTIAITOR_PROVIDER, default "harvard")
NEGOTIAITOR_DEMO=1 uvicorn app.main:app --port 8000  # canned responses, no key, no cost

# Frontend, run from frontend/
npm run dev      # :5173, proxies /api to :8000
npm run build    # tsc -b + vite build
npm run lint     # oxlint; keep it warning-free
```

## Backend layout (`backend/app/`)

- `engine.py`: `RunController` runs one negotiation as an asyncio task and appends every state change to an event log. SSE clients replay that log from `Last-Event-ID`. `RunRegistry` builds a new LLM client for each run.
- `prompts.py`: all prompt text.
- `llm.py`: the `LLM` protocol plus `AnthropicLLM` (the only code that calls the API) and `HarvardBedrockClient`. `demo_llm.py` and `tests/fakes.py` implement the same protocol.
- `costs.py`: prices every call from its `usage`. Prices are in `config.PRICING`; `canonical_model()` maps Bedrock IDs onto them.
- `schemas.py` defines the shared types; `frontend/src/api/types.ts` mirrors it by hand. Update both together, and update the event reducer in `frontend/src/api/useRun.ts` when you add an event type.

## Invariants that are easy to break

- **Negotiator message lists must stay append-only.** `negotiator_messages()` has to produce, for turn N+1, an exact extension of turn N's list; otherwise the prompt cache stops hitting. Don't put per-turn state (timestamps, the "current" proposal) into earlier messages. A test enforces this: `test_message_prefix_is_stable_between_turns`.
- **Each agent sees only its own material.** It gets its private docs, the shared docs, and coach notes addressed to it. The observer sees everything. Thinking blocks are replayed only to the agent that produced them, and they're required alongside its tool calls because Haiku runs with `budget_tokens` thinking.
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
- Visual language: the two sides face each other across a centre line. Side A is steel blue, side B is brass, the observer is violet, and a gold star marks the user's role. Labels use sentence case, never all caps.

## Git

- Work on feature branches, never directly on `main`.
- Commit messages explain the *why*, and end with the `Co-Authored-By` line.

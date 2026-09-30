# NegotiAItor

Practice for a real negotiation by watching two AI agents play it out first. Each side gets its own private case documents plus the shared ones. They negotiate turn by turn: propose, accept, reject, or walk away. Afterwards an observer analyzes how *your* side did.

## Providers and models

The key lives in `api-key.json` at the repo root as `{"claude-key": "..."}`. The file is git-ignored. Point `NEGOTIAITOR_KEY_FILE` elsewhere to use a different file.

| `NEGOTIAITOR_PROVIDER` | Key | Negotiators | Observer |
|---|---|---|---|
| `harvard` (default) | Harvard API Portal key for HUIT AI Services (Bedrock), sent as `x-api-key` | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | `us.anthropic.claude-sonnet-4-6` |
| `anthropic` | Anthropic Console key (`sk-ant-...`) | `claude-haiku-4-5` | `claude-sonnet-5-5`, with the server-side refusal fallback |

Override the models with `NEGOTIAITOR_NEGOTIATOR_MODEL` / `NEGOTIAITOR_OBSERVER_MODEL`. The Harvard gateway has three limits:

- It refuses Sonnet 5.5 (403, "not available through Harvard's Bedrock API").
- Its Sonnet 5 rejects structured outputs, which the observer's report relies on. That's why the observer runs on Sonnet 4.6 there.
- It doesn't support top-level automatic caching or server-side fallbacks.

The `us.` IDs keep processing in the US. Negotiators think briefly before each turn (a 1,500-token budget), which stops them misjudging offers.

Check your remaining monthly budget with `curl -H "x-api-key: $KEY" https://apis.huit.harvard.edu/ais-bedrock-llm/apigee/quota`.

## Running it

```bash
# Backend (FastAPI, conda env cs2822r)
cd backend
conda run -n cs2822r pip install -r requirements.txt   # first time only
conda run -n cs2822r --no-capture-output uvicorn app.main:app --reload --port 8000

# Frontend (Vite + React + TypeScript + SASS modules), in another terminal
cd frontend
npm install        # first time only
npm run dev        # http://localhost:5173 (proxies /api to :8000)
```

**Demo mode:** start the backend with `NEGOTIAITOR_DEMO=1` to use canned responses. It needs no API key and costs nothing, which is handy for UI work.

Runs are saved as JSON in `backend/data/runs/` (git-ignored). Override the location with `NEGOTIAITOR_DATA_DIR`.

## How a run works

1. **Setup.** Name both roles and star the one you'll play. Drop each document into the column for whoever has it: side A only, both sides, or side B only. A side with no private documents negotiates from shared information only, and the observer is told so. Red lines are optional; if you leave them blank, the agent infers its own and reports them in its debrief.
2. **Negotiation.** Turns stream live over Server-Sent Events. You can pause, send a private coach note to either side, and resume, or stop at any point and still get the analysis. Formal moves arrive through a `negotiation_action` tool call.
3. **Debriefs.** Each negotiator privately tells the observer its real red lines (given, inferred, or improvised), what moved it, and what it held back.
4. **Analysis.** The observer reads every document, the transcript, and both debriefs. It then reports missed opportunities, gaps in your argument, what to find out beforehand, which assumptions the agents made, and how far to trust the run.

Every API call is priced from its token usage (including cache reads and writes). The cost shows up per round in the chat, as a running total in the header, and as a full breakdown under the analysis. Prices are in `backend/app/config.py`; `frontend/src/state/setupDraft.ts` holds the pre-run estimate.

## Tests

```bash
cd backend && conda run -n cs2822r python -m pytest   # uses a scripted fake LLM, no API calls
cd frontend && npm run build && npm run lint
```

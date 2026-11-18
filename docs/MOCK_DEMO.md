# Demo mode (frontend-only mock)

A replay of a real case that runs entirely in the browser. Nothing is uploaded, no backend runs and nothing costs money. Every screen, number and transcript comes from a real run; only the waiting is shorter (about 1 minute end to end instead of 20).

The real app is unaffected: the mock only switches on with `npm run mock`.

## Launch

You need one real case that has been explored, and ideally one tested move.

```bash
# 1. Export that case as the demo data (once, or whenever you want new data)
backend/.venv/bin/python backend/scripts/export_mock.py <case_id>

# 2. Start the demo (no backend needed)
cd frontend
npm run mock
```

Open **http://localhost:5174**. The real app keeps using port 5173, so both can run at once.

To find a case id, look in `backend/data/cases/`: each file name is a case id.

## What happens

| Step | You do | The demo does |
|---|---|---|
| Upload | Drop any files, or click **Use the demo case** | Ignores the files and loads the recorded case (about 3 s) |
| Explore | Click **Start exploring** | Designing, then 8 simulations with live rings, then the conclusions (about 20 s) |
| Learn | Answer the quiz, then review what you missed | The real quiz; each miss comes back asked a new way |
| Strategize | Click the input, or the first suggestion | Fills in the recorded move. Press Enter: matching, 3 simulations, then the recorded prediction (about 10 s) |

Any move you type returns the recorded result. Opening a simulation shows its full real transcript. Pause, coach notes and Retry are disabled in the demo.

## Reset

Delete the case from the home page, or close the tab. The demo keeps its state in this tab only.

## Data and privacy

`frontend/public/mock/fixture.json` holds the case documents and transcripts. It is git-ignored; never commit it. On a fresh clone the demo shows "No demo data" until you export a case.

## Speed

Phase timings are the `T` constants at the top of `frontend/src/mock/mockApi.ts`.

## Live session

On Strategize, **Go live** replays a recorded class session (Red Cross Alpha and Global Relief, Nov 16, 2026): the transcript appears line by line while the panel tracks who they sound like, which lessons come up, the notes and the map. **End session** shows the notes and what the preparation got right and missed. Add `?speed=3` to the live URL to play faster.

The session lives in `frontend/public/mock/live.json`. It is a recording of real people, so like the fixture it is git-ignored; get it from the team folder. It pairs with the Rehab Referrals case as the demo fixture. `docs/LIVE_SESSIONS.md` explains the format and the real build.

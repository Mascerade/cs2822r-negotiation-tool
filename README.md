# NegotiAItor

Prepare for a real two-party negotiation:

1. **Explore.** Drop in your materials. Claude guesses who the other side might be, then simulates your strategies against each guess.
2. **Learn.** A short adaptive quiz on what the simulations taught.
3. **Strategize.** Test a move on a map of the players and see what shifts.
4. **Go live** (demo). Keep it open at the table: it transcribes, tracks who you are really facing, and writes the notes. See `docs/LIVE_SESSIONS.md`.

`VISION.md` defines the product. `docs/V2_GUIDE.md` explains how it works.

## Does it predict real people?

We run NegotiAItor on **300 real human negotiations** from public research datasets. It sees only what one side knew beforehand. Then we check its simulations against what the other side actually said and how it ended.

### Results

<!-- RESULTS:START -->
300 cases, $55. NegotiAItor beats the baseline on every metric overall. On Craigslist it ties on real moves (63% vs 63%) and on the buyer's hidden target (42% vs 36%, CI crosses 0): price haggling is predictable enough that one guess does about as well. Per-dataset tables: `eval/results/v2-300.md`.

| Metric | NegotiAItor | One-call baseline | Difference [95% CI] |
|---|---|---|---|
| Real outcome predicted | 77% | 48% | +30 pts [+24, +35] |
| Real moves covered | 70% | 58% | +12 pts [+8, +15] |
| Cases with at least half the moves covered | 82% | 69% | +13 pts [+8, +19] |
| Hidden priority or target found (235 cases) | 85% | 20% | +64 pts [+57, +71] |
<!-- RESULTS:END -->

### How it works

For each case:

1. **Product.** NegotiAItor gets two documents, the shared scenario and the user's private brief, and runs its normal Explore step (counterpart personas plus 8 simulations on Haiku 5.5).
2. **Baseline.** One Sonnet 5.5 call reads the same two documents and predicts the counterpart's moves, hidden priority and the outcome.
3. **Judge.** Sonnet 5.5 lists 3 to 8 moves the counterpart really made and marks whether each prediction contains each move, quoting evidence. It also reads each persona's top item or target price and each simulation's ending.
4. **Score.** Code, not the model, turns those labels into the numbers:

| Metric | Counts as a hit when |
|---|---|
| Real outcome predicted | Any simulation ends like the real negotiation: both no deal, a price within 10%, or each item within 1 of the real split. The baseline gets its one guess. |
| Real moves covered | A real move appears in any simulation (or in the baseline). Share of moves, per case. |
| Cases with at least half the moves covered | Real moves covered is 50% or more for that case. |
| Hidden priority or target found | Any persona has their real top item, or a target price within 10% of the real one. Craigslist counts only cases where the other side is the buyer: the dataset sets every seller's target to the listed price, so it isn't hidden. |

Differences come with a paired bootstrap 95% confidence interval. Full per-dataset tables are in `eval/results/`.

**Checking the judge.** Claude Opus 5.5 re-labeled 20 random cases (90 moves) blind, without seeing the judge's labels. It agreed on 88% of NegotiAItor labels (Cohen's kappa 0.73) and 82% of baseline labels (0.63), found every extracted move really in the transcript, and put the gap at +12 pts where the judge had +8. Details: `eval/results/audit-v2-300.md`.

### Data

| Dataset | Negotiation | Cases in pool | In the 300 | License |
|---|---|---|---|---|
| [CaSiNo](https://github.com/kushalchawla/CaSiNo) (NAACL 2021) | Two campers split food, water, firewood | 1,030 | 120 | CC BY 4.0 |
| [CraigslistBargain](https://stanfordnlp.github.io/cocoa/) (EMNLP 2018) | Buyer and seller haggle over a real listing | 4,533 | 120 | MIT (repo) |
| [Deal or No Deal](https://github.com/facebookresearch/end-to-end-negotiator) (EMNLP 2017) | Two people split books, hats, balls | 545 | 60 | CC BY-NC 4.0 |

All are dialogues between real people, recorded with both sides' private briefs and the outcome. We alternate which side the user plays. The case ids are fixed in `eval/splits/v2-300.json`.

Each case has `documents` (all the product sees) and `truth` (only for scoring). One real case, trimmed:

```json
{
  "id": "casino-0146",
  "documents": [
    {"filename": "Scenario.txt", "owner": "shared", "text": "You and another camper ... split three extra packages each of Food, Water and Firewood ..."},
    {"filename": "Your brief.txt", "owner": "user", "text": "Your priorities (private):\n- Food: High, 5 points per package\n- Firewood: Medium, 4\n- Water: Low, 3 ..."}
  ],
  "truth": {
    "counterpart_brief": "Their priorities (private):\n- Water: High ...\n- Firewood: Medium ...\n- Food: Low ...",
    "counterpart_priorities": ["Water", "Firewood", "Food"],
    "counterpart_said": [{"turn": 0, "text": "Ok, so I like water a lot.", "labels": ["self-need"]}],
    "outcome": {"type": "deal", "terms": {"user_gets": {"Food": 1, "Firewood": 2, "Water": 1},
                                         "counterpart_gets": {"Food": 2, "Firewood": 1, "Water": 2}}}
  }
}
```

Three scored examples, one per dataset:

| Case | User knew | Hidden from user | What happened | Judged |
|---|---|---|---|---|
| `casino-0146` | Food matters most, then firewood | They want water most | "I like water a lot." "I like a little firewood." Deal: they get 2 food, 1 firewood, 2 water | Moves 4/5 vs baseline 2/5. Missed "one firewood and one water". Outcome: no simulation within 1 on every item |
| `craigslist-C_efe36c78...` | Buyer of a $350 Aeron chair, target $175 | Seller's mood and floor (their $350 target is the list price, so not scored) | "I can bring it down to $275." "I really need it gone." Deal at $175 | Moves 5/6 vs 3/6. Outcome missed: 2 of 8 simulations closed, at $195 and $200 |
| `dealornodeal-0201` | Values hats 2, balls 3, books 0 | They value hats 4, books 1, balls 0 | "I need the hats and the books." "That is the best deal." Deal: they get 2 hats, 1 book | Moves 3/3 vs 0/3. Priority found. Outcome predicted |

### Reproduce

```bash
python3 eval/build_dataset.py      # downloads the corpora to eval/raw/, writes eval/cases/ (both git-ignored)
NEGOTIAITOR_PROVIDER=anthropic backend/.venv/bin/python eval/run_eval.py --name v2-300 --split v2-300.json --gate 0 --parallel 6
python3 eval/report.py v2-300
python3 eval/audit.py score v2-300  # judge vs blind re-labels in eval/audit/
```

The run calls the real API: about $0.18 per case, so about $55 for all 300. Re-running skips finished cases. `eval/README.md` has the case format and per-dataset fields.

### Limits

- **Many guesses versus one.** NegotiAItor gets credit if any of its personas or 8 simulations is right; the baseline makes one guess. That is how the product is meant to be used (prepare for the range), but it favors the product. In CaSiNo, for example, four personas can cover all three items.
- **Simple negotiations.** Short briefs and 1 to 3 issues, unlike our multi-document humanitarian cases.
- **Crowdworkers.** Real people, but playing a set scenario for small stakes.
- **The judge is a model.** A second, stronger model agrees with it (above), but no human has audited the labels.
- **Possible training-data exposure.** These datasets are public.

## Run it

```bash
# Backend (FastAPI, Python 3.12)
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time
.venv/bin/uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 2

# Frontend (Vite + React + TypeScript), in another terminal
cd frontend
npm install        # first time
npm run dev        # http://localhost:5173
```

No key needed to try it:

- `npm run mock` (frontend only) replays a real case in the browser. See `docs/MOCK_DEMO.md`.
- `NEGOTIAITOR_DEMO=1` on the backend returns canned responses for every step.

Cases and simulations are saved under `backend/data/` (git-ignored). Override with `NEGOTIAITOR_DATA_DIR`.

## Keys and models

Put your key in `api-key.json` at the repo root as `{"claude-key": "..."}` (git-ignored), or set `ANTHROPIC_API_KEY`. Inside Claude Code, unset `ANTHROPIC_BASE_URL` first.

| `NEGOTIAITOR_PROVIDER` | Key | Simulations | Analysis, quiz, map |
|---|---|---|---|
| `harvard` (default) | Harvard API Portal key | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | `us.anthropic.claude-sonnet-4-6` |
| `anthropic` | Anthropic Console key | `claude-haiku-5-5` | `claude-sonnet-5-5` |

Override with `NEGOTIAITOR_NEGOTIATOR_MODEL` and `NEGOTIAITOR_OBSERVER_MODEL`. The Harvard gateway refuses Sonnet 5.5 and structured outputs on Sonnet 5, hence Sonnet 4.6 there. `docs/MODEL_STUDY.md` explains the choice.

## Cost

On the Anthropic API, exploring a 28-document case (8 simulations) costs about $0.55 and a strategy test about $0.25. The app shows an estimate before you start and a running total. Prices live in `backend/app/config.py`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest      # fake LLM, no API calls
cd frontend && npm run build && npm run lint
```

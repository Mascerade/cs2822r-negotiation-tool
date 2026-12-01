# Eval dataset

Real human negotiations with each side's private information and the recorded outcome. We give NegotiAItor only what one side knew beforehand, let it simulate, and score its predictions against what really happened.

```bash
python3 eval/build_dataset.py   # fetches the corpora once, converts them, writes the v1 sample
```

## Sources

| Source | What it is | Cases | Hidden info per side | Outcome | License |
|---|---|---|---|---|---|
| [CaSiNo](https://github.com/kushalchawla/CaSiNo) (Chawla et al., NAACL 2021) | Two campers split food, water and firewood | 1,030 (1,005 deals, 25 walk-aways) | Priority ranking plus the person's own reasons | Final split or walk-away; per-line strategy labels on about 400 dialogues | CC BY 4.0 |
| [CraigslistBargain](https://stanfordnlp.github.io/cocoa/) (He et al., EMNLP 2018) | Buyer and seller haggle over a real Craigslist listing | 4,533 (3,797 deals, 736 no deal) | Target price | Final price or no deal | MIT (cocoa repository) |
| [Deal or No Deal](https://github.com/facebookresearch/end-to-end-negotiator) (Lewis et al., EMNLP 2017) | Two people split books, hats and balls | 545 (402 deals, 143 no deal) | Private value of each item | Final split or no deal | CC BY-NC 4.0 |

All three are dialogues between real people, recorded with both sides' private briefs. Raw files go to `eval/raw/` and converted cases to `eval/cases/<source>.jsonl`. Both folders are git-ignored; rebuild them with the command above.

## The v1 sample

`eval/splits/v1.json` (committed) names the cases we score: 100 CaSiNo, 100 CraigslistBargain and 50 Deal or No Deal, drawn at random with seed 2822. Every run scores the same 250 cases. At about $0.40 per case with the default models, a full pass costs about $100, so start with a slice.

## Case format

Each line of `eval/cases/<source>.jsonl` is one case:

```json
{
  "id": "casino-0000",
  "source": "casino",
  "license": "CC BY 4.0",
  "title": "Campsite supplies split",
  "parties": {"user": "Camper (you)", "counterpart": "Other camper"},
  "documents": [
    {"filename": "Scenario.txt", "owner": "shared", "text": "..."},
    {"filename": "Your brief.txt", "owner": "user", "text": "Your priorities (private): ..."}
  ],
  "truth": {
    "counterpart_brief": "Their priorities (private): ...",
    "counterpart_said": [{"turn": 1, "text": "...", "labels": ["other-need"]}],
    "user_said": [],
    "outcome": {"type": "deal", "terms": {"user_gets": {}, "counterpart_gets": {}}}
  }
}
```

- `documents` is the only thing NegotiAItor sees: the shared scenario and the user's own private brief.
- `truth` is only for scoring, never for the product. Each source adds its own structured fields:
  - CaSiNo: `counterpart_priorities` (ranked) and `points`
  - CraigslistBargain: `counterpart_target` and `listed_price`
  - Deal or No Deal: `counterpart_values`
- **Whose side we take:** it alternates, to avoid bias. CaSiNo alternates the two campers, and CraigslistBargain alternates seller and buyer. Deal or No Deal uses the side the file was recorded from.

## What each case lets us measure

| Metric | Ground truth used | Question |
|---|---|---|
| Hidden-brief recall | `counterpart_priorities` / `counterpart_target` / `counterpart_values` | Did one of our guessed personas match their real priorities, or come within range of their real target? |
| Argument recall | `counterpart_said` (plus CaSiNo strategy labels) | What share of the arguments they really made did our simulations or lessons predict? |
| Outcome hit | `outcome` | Did the real outcome (deal or not; the price or split) fall inside our predicted range? |
| Calibration | `outcome` and `counterpart_said` | Do high-confidence lessons come true more often than low-confidence ones? |
| Baseline gap | All of the above | Does NegotiAItor beat one plain Sonnet call that reads the same documents and predicts the same things? |

## Limits

- **Simpler than our real use case.** These are low-stakes, single-issue or three-issue negotiations with short briefs, not multi-document humanitarian cases. They test whether the method predicts people, not how it handles 28 documents.
- **The people were paid crowdworkers.** They had real incentives in some studies (CaSiNo paid bonuses by points), but they were playing a set scenario.
- **The model may have seen them.** These public research datasets could be in its training data. Each dialogue is unremarkable, so memorizing a specific one is unlikely, but report this.
- **Class simulations are excluded.** They have no real outcome (the class sessions were themselves simulations). Their materials are in `negotiation-docs/class-sims/` and are not part of this dataset.

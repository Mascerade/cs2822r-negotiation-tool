"""Build the NegotiAItor eval dataset from public human-negotiation corpora.

    python3 eval/build_dataset.py            # fetch (once), convert everything, draw the v1 sample

Every dialogue becomes one case in a single format (see eval/README.md):
  documents  what our user would have known BEFORE negotiating: the shared scenario and their own brief
  truth      what really happened, for scoring: the other side's hidden brief, what they actually said,
             and the recorded outcome

Raw data lands in eval/raw/, converted cases in eval/cases/<source>.jsonl (both git-ignored; the sources'
licences are in eval/README.md). The sample ids for the eval go in eval/splits/v1.json, which is committed so
every run scores the same cases. Standard library only.
"""

from __future__ import annotations

import json
import random
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW, CASES, SPLITS = ROOT / "raw", ROOT / "cases", ROOT / "splits"

SOURCES = {
    "casino.json": "https://raw.githubusercontent.com/kushalchawla/CaSiNo/main/data/casino.json",
    "craigslist_train.json": "https://worksheets.codalab.org/rest/bundles/0xd34bbbc5fb3b4fccbd19e10756ca8dd7/contents/blob/parsed.json",
    "dnd_test.txt": "https://raw.githubusercontent.com/facebookresearch/end-to-end-negotiator/master/src/data/negotiate/test.txt",
}
LICENSES = {"casino": "CC BY 4.0", "craigslist": "MIT (cocoa repository)", "dealornodeal": "CC BY-NC 4.0"}
SAMPLE = {"casino": 100, "craigslist": 100, "dealornodeal": 50}
SEED = 2822


def fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (RAW / name).exists():
            print("fetching", name)
            (RAW / name).write_bytes(urllib.request.urlopen(url).read())


def case(cid: str, source: str, title: str, user: str, counterpart: str, scenario: str, brief: str, truth: dict) -> dict:
    return {
        "id": cid,
        "source": source,
        "license": LICENSES[source],
        "title": title,
        "parties": {"user": user, "counterpart": counterpart},
        "documents": [
            {"filename": "Scenario.txt", "owner": "shared", "text": scenario},
            {"filename": "Your brief.txt", "owner": "user", "text": brief},
        ],
        "truth": truth,
    }


# ------------------------------------------------------------------ CaSiNo

CASINO_POINTS = {"High": 5, "Medium": 4, "Low": 3}
CASINO_SCENARIO = (
    "You and another camper are about to go camping at the same site. Before the trip you have to agree how to split "
    "three extra packages each of Food, Water and Firewood (9 packages in all). Every package goes to exactly one of you; "
    "you both already have basic supplies. Each of you values the three items differently and doesn't know how the other "
    "values them. If you can't agree, either of you can walk away, and each of you then gets 5 points."
)


def casino_brief(info: dict) -> str:
    ranked = sorted(info["value2issue"].items(), key=lambda kv: -CASINO_POINTS[kv[0]])
    lines = [f"- {issue}: {level} priority, {CASINO_POINTS[level]} points per package" for level, issue in ranked]
    reasons = [f"- {info['value2issue'][level]}: {info['value2reason'][level]}" for level, _ in ranked]
    return "Your priorities (private):\n" + "\n".join(lines) + "\n\nWhy:\n" + "\n".join(reasons)


def convert_casino() -> list[dict]:
    out = []
    for i, d in enumerate(json.loads((RAW / "casino.json").read_text())):
        user_id = "mturk_agent_1" if i % 2 == 0 else "mturk_agent_2"
        them_id = "mturk_agent_2" if user_id == "mturk_agent_1" else "mturk_agent_1"
        labels = {text: tags.split(",") for text, tags in d.get("annotations") or []}
        said = {user_id: [], them_id: []}
        outcome = {"type": "walk_away", "terms": None}
        for turn, msg in enumerate(d["chat_logs"]):
            if msg["text"] == "Submit-Deal":
                you, them = msg["task_data"]["issue2youget"], msg["task_data"]["issue2theyget"]
                mine, theirs = (you, them) if msg["id"] == user_id else (them, you)
                outcome = {"type": "deal", "terms": {"user_gets": {k: int(v) for k, v in mine.items()},
                                                     "counterpart_gets": {k: int(v) for k, v in theirs.items()}}}
            elif msg["text"] == "Walk-Away":
                outcome = {"type": "walk_away", "terms": None}
            elif msg["text"] not in ("Accept-Deal", "Reject-Deal"):
                said[msg["id"]].append({"turn": turn, "text": msg["text"], "labels": labels.get(msg["text"], [])})
        if outcome["type"] == "deal" and d["chat_logs"][-1]["text"] != "Accept-Deal":
            outcome["type"] = "no_deal"
        them = d["participant_info"][them_id]
        out.append(case(
            f"casino-{d['dialogue_id']:04d}", "casino", "Campsite supplies split", "Camper (you)", "Other camper",
            CASINO_SCENARIO, casino_brief(d["participant_info"][user_id]),
            {
                "counterpart_brief": casino_brief(them).replace("Your", "Their"),
                "counterpart_priorities": [them["value2issue"][lvl] for lvl in ("High", "Medium", "Low")],
                "counterpart_said": said[them_id],
                "user_said": said[user_id],
                "outcome": outcome,
                "points": {"user": d["participant_info"][user_id]["outcomes"]["points_scored"],
                           "counterpart": them["outcomes"]["points_scored"]},
            },
        ))
    return out


# ------------------------------------------------------- CraigslistBargain

def convert_craigslist() -> list[dict]:
    out = []
    for i, d in enumerate(json.loads((RAW / "craigslist_train.json").read_text())):
        kbs = d["scenario"]["kbs"]
        item = kbs[0]["item"]
        role_of = {a: kbs[a]["personal"]["Role"] for a in (0, 1)}
        user = next(a for a in (0, 1) if role_of[a] == ("seller" if i % 2 == 0 else "buyer"))
        them = 1 - user
        said = {0: [], 1: []}
        for turn, e in enumerate(d["events"]):
            if e["action"] == "message" and str(e["data"]).strip():
                said[e["agent"]].append({"turn": turn, "text": str(e["data"]).strip(), "labels": []})
            elif e["action"] == "offer":
                said[e["agent"]].append({"turn": turn, "text": f"[formal offer: ${e['data']['price']}]", "labels": ["offer"]})
        if len(said[0]) + len(said[1]) < 4:
            continue
        o = d.get("outcome") or {}
        price = (o.get("offer") or {}).get("price")
        outcome = {"type": "deal", "terms": {"price": price}} if o.get("reward") == 1 and price else {"type": "no_deal", "terms": None}
        description = " ".join(item["Description"]).strip()
        scenario = (f"Craigslist listing ({item['Category']}): {item['Title']}\nListed price: ${item['Price']}\n\n"
                    f"{description}\n\nA buyer and the seller are chatting to agree on a price.")
        def brief(a: int) -> str:
            return f"You are the {role_of[a]}. Your private target price is ${kbs[a]['personal']['Target']}."
        out.append(case(
            f"craigslist-{d['uuid']}", "craigslist", item["Title"][:80], f"{role_of[user].title()} (you)", role_of[them].title(),
            scenario, brief(user),
            {
                "counterpart_brief": brief(them).replace("You are", "They are").replace("Your", "Their"),
                "counterpart_target": kbs[them]["personal"]["Target"],
                "listed_price": item["Price"],
                "counterpart_said": said[them],
                "user_said": said[user],
                "outcome": outcome,
            },
        ))
    return out


# ---------------------------------------------------------- Deal or No Deal

ITEMS = ("books", "hats", "balls")


def dnd_values(nums: list[int]) -> dict:
    return {ITEMS[k]: {"count": nums[2 * k], "value": nums[2 * k + 1]} for k in range(3)}


def tag(line: str, name: str) -> str:
    m = re.search(rf"<{name}>(.*?)</{name}>", line)
    if m is None:
        raise ValueError(f"No <{name}> in line: {line[:80]}")
    return m.group(1).strip()


def convert_dnd() -> list[dict]:
    out, seen = [], set()
    for line in (RAW / "dnd_test.txt").read_text().splitlines():
        grab = lambda name: tag(line, name)  # noqa: E731
        mine, theirs = dnd_values([int(x) for x in grab("input").split()]), dnd_values([int(x) for x in grab("partner_input").split()])
        turns = [t.strip() for t in grab("dialogue").split("<eos>") if t.strip()]
        # Every dialogue appears twice, once from each side: the same text with YOU and THEM swapped.
        text = grab("dialogue")
        swapped = text.replace("YOU:", "\0").replace("THEM:", "YOU:").replace("\0", "THEM:")
        key = min(text, swapped)
        if key in seen:
            continue
        seen.add(key)
        said = {"YOU": [], "THEM": []}
        for turn, t in enumerate(turns):
            who, _, text = t.partition(":")
            if text.strip() and "<selection>" not in text:
                said.setdefault(who.strip(), []).append({"turn": turn, "text": text.strip(), "labels": []})
        picks = grab("output").split()
        if len(picks) == 6 and all("=" in p for p in picks):
            got = [int(p.split("=")[1]) for p in picks]
            outcome = {"type": "deal", "terms": {"user_gets": dict(zip(ITEMS, got[:3])), "counterpart_gets": dict(zip(ITEMS, got[3:]))}}
        else:
            outcome = {"type": "no_deal", "terms": None}
        counts = ", ".join(f"{v['count']} {k}" for k, v in mine.items())
        scenario = (f"You and another person are splitting {counts}. Every item goes to one of you. Each of you privately "
                    "values each kind of item (your values add up to 10 points across all items). If you don't agree, "
                    "both of you get 0.")
        def brief(v: dict, who: str) -> str:
            return f"{who} values (private): " + ", ".join(f"{k} {x['value']} points each" for k, x in v.items())
        out.append(case(
            f"dealornodeal-{len(out):04d}", "dealornodeal", "Split books, hats and balls", "You", "The other person",
            scenario, brief(mine, "Your"),
            {
                "counterpart_brief": brief(theirs, "Their"),
                "counterpart_values": {k: x["value"] for k, x in theirs.items()},
                "counterpart_said": said.get("THEM", []),
                "user_said": said.get("YOU", []),
                "outcome": outcome,
            },
        ))
    return out


def main() -> None:
    fetch()
    CASES.mkdir(parents=True, exist_ok=True)
    SPLITS.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    split = {}
    for source, convert in (("casino", convert_casino), ("craigslist", convert_craigslist), ("dealornodeal", convert_dnd)):
        cases = convert()
        with (CASES / f"{source}.jsonl").open("w") as f:
            for c in cases:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        split[source] = sorted(c["id"] for c in rng.sample(cases, min(SAMPLE[source], len(cases))))
        outcomes = {}
        for c in cases:
            outcomes[c["truth"]["outcome"]["type"]] = outcomes.get(c["truth"]["outcome"]["type"], 0) + 1
        print(f"{source}: {len(cases)} cases {outcomes}; sampled {len(split[source])}")
    (SPLITS / "v1.json").write_text(json.dumps({"seed": SEED, "cases": split}, indent=1) + "\n")
    print("wrote", SPLITS / "v1.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Export the public Roots Quest catalogue (rewards + published promotions) from Lark Base to data.json.

Needs `lark-cli` logged in. Only catalogue tables are read: never Members, ledgers or anything with
customer data, because data.json is published on a public site.
Usage: python sync.py   then commit data.json.
"""
import datetime, json, os, shutil, subprocess, tempfile

BASE = os.environ.get("ROOTS_QUEST_BASE", "HQgkbwwWVaPYhesxAO1jABtLpFg")
HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC_TABLES = {"Rewards", "Promotions"}  # allow-list: data.json is public
DEMO_TABLES = {"Members", "Seed Ledger", "Quests"}  # read only by export_demo(), which keeps fictional members only


def rows(table, fields):
    assert table in PUBLIC_TABLES | DEMO_TABLES, f"{table} is not an allowed table"
    out = os.path.join(tempfile.mkdtemp(), "rows.ndjson")
    args = [shutil.which("lark-cli"), "base", "+record-list", "--base-token", BASE, "--table-id", table,
            "--format", "ndjson", "--output", out, "--as", "user"]
    for f in fields:
        args += ["--field-id", f]
    res = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if res.returncode or not os.path.exists(out):
        raise SystemExit(f"Reading {table} failed: {(res.stdout + res.stderr)[:300]}")
    with open(out, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def one(v):
    return (v[0] if isinstance(v, list) and v else v) or ""


def date(v):
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)):  # epoch ms
        return datetime.datetime.fromtimestamp(v / 1000).date().isoformat()
    return str(v)[:10].replace("/", "-")


def main():
    today = datetime.date.today().isoformat()
    rewards = [{"name": r["Reward"], "type": one(r.get("Type")), "seeds": int(float(r.get("Seed cost") or 0)),
                "desc": r.get("Description") or "", "tags": r.get("Tags") or []}
               for r in rows("Rewards", ["Reward", "Type", "Seed cost", "Description", "Tags", "Available"])
               if r.get("Available") in (True, "true")]
    promos = []
    for r in rows("Promotions", ["Promotion", "Description", "Type", "Starts", "Ends", "Bonus seeds", "Tags",
                                 "Segments", "Call to action", "Published"]):
        if r.get("Published") not in (True, "true") or (date(r.get("Ends")) and date(r.get("Ends")) < today):
            continue
        promos.append({"title": r["Promotion"], "desc": r.get("Description") or "", "type": one(r.get("Type")),
                       "starts": date(r.get("Starts")), "ends": date(r.get("Ends")),
                       "seeds": int(float(r.get("Bonus seeds") or 0)), "tags": r.get("Tags") or [],
                       "segments": r.get("Segments") or [], "cta": one(r.get("Call to action"))})
    rewards.sort(key=lambda r: r["seeds"])
    promos.sort(key=lambda p: p["starts"])
    data = {"updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "rewards": rewards, "promotions": promos}
    with open(os.path.join(HERE, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"data.json: {len(rewards)} rewards, {len(promos)} promotions")
    export_demo()


LEVELS = [(0, "Seed"), (200, "Sprout"), (500, "Seedling"), (1000, "Sapling"), (2000, "Tree"), (3500, "Old Root")]
DIET = {"Everything": "all", "Mostly plants": "mostly", "Vegetarian": "veg", "Vegan": "vegan"}
SPICE = {"None": "0", "Mild": "1", "Medium": "2", "Hot": "3"}


def is_demo(m):
    return str(m.get("Member", "")).startswith("Demo · ") and str(m.get("Phone", "")).startswith("+60120000")


def export_demo():
    """Write demo-members.json for the app's demo login. Fictional members only: this file is public."""
    members = rows("Members", ["Member", "Phone", "Segment", "Diet", "Favourite cuisines", "Spice level", "Seed balance"])
    real = [m for m in members if not is_demo(m)]
    if real:  # never publish a real customer, even by accident
        raise SystemExit(f"Refusing demo export: {len(real)} member(s) are not fictional demo records")
    quests = {q["record_id"]: q["Quest"] for q in rows("Quests", ["Quest"])}
    rewards = {r["record_id"]: r["Reward"] for r in rows("Rewards", ["Reward"])}
    ledger = rows("Seed Ledger", ["Member", "Seeds", "Reason", "Quest", "Reward", "Date"])
    out = {}
    for m in members:
        mine = [e for e in ledger if any(x.get("id") == m["record_id"] for x in e.get("Member") or [])]
        mine.sort(key=lambda e: str(e.get("Date") or ""), reverse=True)
        earned = sum(int(e.get("Seeds") or 0) for e in mine if int(e.get("Seeds") or 0) > 0)
        level = max(i for i, (t, _) in enumerate(LEVELS) if earned >= t)
        done = {}
        for e in mine:
            for q in e.get("Quest") or []:
                done[quests.get(q["id"], "")] = done.get(quests.get(q["id"], ""), 0) + 1

        def label(e):
            link = (e.get("Quest") or e.get("Reward") or [{}])[0].get("id")
            return quests.get(link) or rewards.get(link) or one(e.get("Reason"))

        name = m["Member"].removeprefix("Demo · ")
        out[m["Phone"]] = {
            "name": name, "first": name.split()[0], "segment": one(m.get("Segment")),
            "diet": DIET.get(one(m.get("Diet")), "all"), "cuisines": m.get("Favourite cuisines") or [],
            "spice": SPICE.get(one(m.get("Spice level")), "1"), "seeds": int(float(m.get("Seed balance") or 0)),
            "earned": earned, "level": level + 1, "levelName": LEVELS[level][1],
            "next": LEVELS[level + 1][0] if level + 1 < len(LEVELS) else earned, "quests": done,
            "activity": [{"date": date(e.get("Date")), "what": label(e) or "Seeds", "seeds": int(e.get("Seeds") or 0)}
                         for e in mine[:8]]}
    with open(os.path.join(HERE, "demo-members.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"demo-members.json: {len(out)} fictional members")


if __name__ == "__main__":
    assert is_demo({"Member": "Demo · A", "Phone": "+60120000001"}) and not is_demo({"Member": "Tan", "Phone": "+60123456789"})
    main()

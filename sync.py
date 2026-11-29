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


def rows(table, fields):
    assert table in PUBLIC_TABLES, f"{table} is not a public table"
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


if __name__ == "__main__":
    main()

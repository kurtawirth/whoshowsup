"""Manual results update after election night: civicAPI's latest counts and calls replace the published copy
(site/src/data/live.json), unless the feed is well below what's published (a sign of a bad reading).

Dry run by default; pass --write to write live.json. Commits nothing. Afterwards, regrade the scorecard:
    .venv/Scripts/python.exe midterms_2026/export_results.py
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.getcwd())
from core import civic_results as cr

WRITE = "--write" in sys.argv
LIVE = "site/src/data/live.json"
FORCED = set()  # races whose published count is known to be a stale high reading; the feed wins regardless
live = json.load(open(LIVE, encoding="utf-8"))
print("published asof", live["asof"], "| called", live["called"], "of", live["total"])
races = {r["race_id"]: r for r in json.load(open("site/src/data/races.json", encoding="utf-8"))}
failed = []
bulk = cr.fetch_bulk(failed)
assert not failed and len(bulk) > 490, (failed, len(bulk))
statewide = [r for r, z in races.items() if z["office"] != "HOUSE"]
single = cr.fetch(statewide, allow_test=False, skipped=[])
print("bulk", len(bulk), "single-race readings", len(single), "of", len(statewide))


def votes(v):
    return (v.get("d") or 0) + (v.get("r") or 0)


now = datetime.now(timezone.utc).isoformat(timespec="seconds")
kept, changed, new_calls, uncalled, flips = [], 0, [], [], []
for rid, z in races.items():
    old = live["races"].get(rid) or {}
    b, s = bulk.get(rid) or {}, single.get(rid) or {}
    cand = b if votes(b) >= votes(s) else s
    use = votes(cand) and (rid in FORCED or votes(cand) >= .99 * votes(old))
    v = dict(old)
    if use:
        v.update({k: cand.get(k) for k in ("pct", "d", "r", "margin")})
        if cand.get("updated"):
            v["updated"] = cand["updated"]
    elif votes(cand):
        kept.append((rid, votes(old), votes(cand), old.get("margin"), cand.get("margin")))
    if s.get("counties"):
        v["counties"] = s["counties"]
    call = b.get("called") or s.get("called") or old.get("called")
    if old.get("called") and (b.get("called") or s.get("called")) and call != old.get("called"):
        flips.append((rid, old.get("called"), call))
    v["called"] = call
    if call:
        v["called_at"] = old.get("called_at") if old.get("called") == call and old.get("called_at") else now
        if old.get("called") != call:
            new_calls.append((rid, old.get("called"), call))
    elif z["race_type"] != "same_party":
        uncalled.append((rid, v.get("pct"), v.get("margin")))
    changed += v != old
    live["races"][rid] = v

contested = [v for rid, v in live["races"].items() if races[rid]["race_type"] != "same_party"]
live.update({"asof": now, "called": sum(1 for v in contested if v.get("called")),
             "reporting": sum(1 for v in contested if votes(v)), "total": len(contested)})
print("changed", changed)
print("kept the published count over a lower feed:", kept)
print("call changed from published:", flips)
print("new calls", len(new_calls), new_calls)
print("still uncalled", len(uncalled), uncalled)
print("called", live["called"], "of", live["total"], "| with votes", live["reporting"], "| mode", live["mode"])
bad = [(r, votes(live["races"][r]), z["expected_votes"]) for r, z in races.items() if z.get("expected_votes") and votes(live["races"][r]) > 1.5 * z["expected_votes"]]
print("over 150% of expected:", bad)
odd = [r for r, z in races.items() if z["race_type"] == "standard" and live["races"][r].get("called") in ("D", "R") and live["races"][r].get("margin") and (live["races"][r]["margin"] > 0) != (live["races"][r]["called"] == "D")]
print("call against the count:", odd)
if WRITE:
    open(LIVE, "w", encoding="utf-8").write(json.dumps(live, separators=(",", ":")))
    print("written")
else:
    print("dry run, nothing written")

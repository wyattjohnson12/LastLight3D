"""
tools/summarize_log.py - a short, readable day-by-day summary of a world's activity log (gamelog.py).

    python3 tools/summarize_log.py                 # the newest log in saves/
    python3 tools/summarize_log.py saves/game-20261130-101500.log.jsonl
"""
import collections
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest():
    logs = glob.glob(os.path.join(HERE, "saves", "*.log.jsonl"))
    return max(logs, key=os.path.getmtime) if logs else None


def counts(c):
    return ", ".join(f"{k} x{n}" for k, n in c.most_common()) or "-"


def main(path):
    days = collections.OrderedDict()
    for raw in open(path):
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        days.setdefault(e.get("d", 0), []).append(e)
    print(f"Log: {path}")
    for d, evs in days.items():
        kills, crafts, built, other = collections.Counter(), collections.Counter(), collections.Counter(), []
        for e in evs:
            ev = e.get("ev")
            if ev == "kill":
                kills[f"{e.get('what')} ({e.get('weapon')})"] += 1
            elif ev == "craft":
                crafts[e.get("item")] += e.get("n", 1)
            elif ev == "built":
                built[e.get("item")] += 1
            elif ev == "boss":
                other.append(f"boss {e.get('what')} {e.get('how')}" + (f" hp {e['hp']}" if "hp" in e else ""))
            elif ev == "down":
                other.append(f"{e.get('who')} DOWN: {e.get('cause')} in {e.get('biome')}")
            elif ev == "search":
                loot = ", ".join(f"{n} {i}" for i, n in (e.get("loot") or {}).items()) or "nothing"
                learned = f"; learned {', '.join(e['learned'])}" if e.get("learned") else ""
                other.append(f"searched {e.get('place')} (tier {e.get('tier')}): {loot}{learned}")
            elif ev == "tamed":
                other.append(f"{e.get('who')} tamed a {e.get('what')}")
            elif ev == "biome":
                other.append(f"{e.get('who')} -> {e.get('biome')}")
            elif ev in ("destroyed", "pet_died"):
                other.append(f"{ev}: {e.get('item') or e.get('what')}")
            elif ev == "day":
                for name, s in (e.get("survivors") or {}).items():
                    gear = ", ".join(s.get("gear", {}).values()) or "none"
                    inv = sum(s.get("inv", {}).values())
                    other.append(f"[{name}] stats {s.get('stats')} | gear: {gear} | {inv} items, "
                                 f"{s.get('pets', 0)} pets | run {s.get('run')}")
                other.append(f"[world] {e.get('difficulty')}, {e.get('structures')} structures, "
                             f"bosses beaten {e.get('bosses_beaten')}")
        print(f"\n== Day {d} ==")
        print(f"  kills:  {counts(kills)}")
        print(f"  crafts: {counts(crafts)}")
        print(f"  built:  {counts(built)}")
        for line in other:
            print(f"  {line}")


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else newest()
    if not p:
        sys.exit("No logs yet (saves/*.log.jsonl) - play a game first.")
    main(p)

"""Make config/promise_rotation.yaml: which day of the cycle each member's promises are reviewed.

Usage (from the repo root):
    python pipeline/tools/make_promise_rotation.py            # 108-day cycle (about 5 people a day)
    python pipeline/tools/make_promise_rotation.py --days 54  # about 10 a day
    python pipeline/tools/make_promise_rotation.py --fresh    # deal everyone out again

When the file already has the same cycle length, everyone keeps the day they have: people who
left are dropped and new members go to the days with the fewest people. That is what to run
after an election, once the public roster lists the new members (`congress` in index.json).

Members of Congress only (the President and cabinet are not scored on promises).
With --fresh, --start or a new --days, people are dealt out in index.json order (state by state), so each day mixes
chambers and states. Someone who joins Congress later and is missing from the file
is given a day automatically by pipeline/tools/ai_plan.py (and listed as "unassigned"
in its output) until this tool is run again.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import CONFIG_DIR, read_json  # noqa: E402

HEADER = """# =============================================================================
# CAMPAIGN-PROMISE ROTATION — who the daily Claude task reviews on which day
# =============================================================================
# Made by: python pipeline/tools/make_promise_rotation.py --days {days}
# (re-run it after the roster changes: people keep their day, new members fill the shortest days).
#
# The cycle is {days} days long and never pauses: day 1 is the day this file
# counts from (`start`), and after day {days} it starts again at day 1. So every
# person is reviewed once every {days} days, about {per_day} people a day.
# Today's day number and today's list: python pipeline/tools/ai_plan.py promises
#
# People on config/watchlist.yaml are also reviewed whenever their last review
# is older than `ai.promises.watchlist_max_age_days` (config/pipeline.yaml).
#
# Fields:
#   cycle_days   length of the cycle
#   start        the date that counts as day 1
#   days         day number -> list of bioguide IDs (comment = name, state)
# =============================================================================
"""


def deal(people: list[dict], n_days: int) -> dict[int, list[dict]]:
    days: dict[int, list[dict]] = {d: [] for d in range(1, n_days + 1)}
    for i, p in enumerate(people):
        days[i % n_days + 1].append(p)
    return days


def keep_days(people: list[dict], n_days: int, old: dict) -> dict[int, list[dict]]:
    """Everyone keeps their day; people who left are dropped; new members go to the shortest days."""
    by_id = {p["id"]: p for p in people}
    days: dict[int, list[dict]] = {d: [by_id.pop(str(i)) for i in old.get(d) or [] if str(i) in by_id] for d in range(1, n_days + 1)}
    for p in people:
        if p["id"] in by_id:
            days[min(days, key=lambda d: (len(days[d]), d))].append(p)
    return days


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=108, help="cycle length in days (default 108)")
    ap.add_argument("--start", default=None, help="date that counts as day 1 (default: keep the file's, or today)")
    ap.add_argument("--fresh", action="store_true", help="deal everyone out again instead of keeping their days")
    args = ap.parse_args()
    if args.days < 1:
        print("--days must be at least 1", file=sys.stderr)
        return 2
    path = CONFIG_DIR / "promise_rotation.yaml"
    import yaml
    old = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    start = args.start or str(old.get("start") or "") or date.today().isoformat()
    people = [p for p in (read_json("index.json") or {}).get("people", []) if p.get("chamber") in ("house", "senate")]
    if not people:
        print("index.json has no members of Congress; run the members step first.", file=sys.stderr)
        return 1
    keep = old.get("cycle_days") == args.days and old.get("days") and not args.fresh and not args.start
    days = keep_days(people, args.days, old["days"]) if keep else deal(people, args.days)
    per_day = -(-len(people) // args.days)
    lines = [HEADER.format(days=args.days, per_day=per_day), f"cycle_days: {args.days}", f'start: "{start}"', "days:"]
    for d, ppl in days.items():
        lines.append(f"  {d}:")
        for p in ppl:
            where = p["state"] + (f"-{p['district']}" if p.get("district") is not None else "")
            lines.append(f"    - {p['id']}   # {p['name']} ({p.get('party') or '-'}, {where})")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(CONFIG_DIR.parent)}: {len(people)} people over {args.days} days (start {start}"
          f"{'; everyone already listed kept their day' if keep else ''}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Make config/promise_rotation.yaml: which day of the cycle each member's promises are reviewed.

Usage (from the repo root):
    python pipeline/tools/make_promise_rotation.py            # 108-day cycle (about 5 people a day)
    python pipeline/tools/make_promise_rotation.py --days 54  # about 10 a day (lighter on usage)

Members of Congress only (the President and cabinet are not scored on promises).
People are dealt out in index.json order (state by state), so each day mixes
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
# (re-run it to rebalance after the roster changes; it rewrites this file).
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=108, help="cycle length in days (default 108)")
    ap.add_argument("--start", default=None, help="date that counts as day 1 (default: keep the file's, or today)")
    args = ap.parse_args()
    if args.days < 1:
        print("--days must be at least 1", file=sys.stderr)
        return 2
    path = CONFIG_DIR / "promise_rotation.yaml"
    start = args.start
    if start is None and path.exists():
        import yaml
        start = str((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("start") or "")
    start = start or date.today().isoformat()
    people = [p for p in (read_json("index.json") or {}).get("people", []) if p.get("chamber") in ("house", "senate")]
    if not people:
        print("index.json has no members of Congress; run the members step first.", file=sys.stderr)
        return 1
    days: dict[int, list[dict]] = {d: [] for d in range(1, args.days + 1)}
    for i, p in enumerate(people):
        days[i % args.days + 1].append(p)
    per_day = -(-len(people) // args.days)
    lines = [HEADER.format(days=args.days, per_day=per_day), f"cycle_days: {args.days}", f'start: "{start}"', "days:"]
    for d, ppl in days.items():
        lines.append(f"  {d}:")
        for p in ppl:
            where = p["state"] + (f"-{p['district']}" if p.get("district") is not None else "")
            lines.append(f"    - {p['id']}   # {p['name']} ({p.get('party') or '-'}, {where})")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(CONFIG_DIR.parent)}: {len(people)} people over {args.days} days (start {start}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

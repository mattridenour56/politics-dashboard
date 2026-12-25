"""Run every data fetcher in order and record status in site/public/data/meta.json.

Usage (from the repo root):
    python pipeline/run_all.py              # run everything except weekly-only fetchers (money)
    python pipeline/run_all.py --only NAME  # run one fetcher (repeatable)
    python pipeline/run_all.py --list       # list fetchers
    python pipeline/run_all.py --accept-shrink NAME   # accept smaller data from this source once

A failing fetcher is logged and marked "error" in meta.json, but never stops the
others. Exit code is 0 unless --strict is given and something failed.

Every fetcher is guarded (pipeline/guards.py, rules in config/guards.yaml): if its new
data is missing or suddenly much smaller, the previous files are put back and the source
is marked "error" with `held: true`.
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import guards  # noqa: E402
from common import now_iso, read_json, redact, write_json  # noqa: E402
from fetchers import load_all  # noqa: E402


def run_one(fetcher, entry: dict, accept_shrink: bool = False) -> bool:
    """Run one fetcher under its guard and update its meta.json entry. True = it worked."""
    snap = guards.Snapshot(fetcher.NAME)
    entry["lastAttempt"] = now_iso()
    entry["held"] = False
    items, error = None, None
    try:
        try:
            result = fetcher.run() or {}
            items = result.get("items")
            entry["warnings"] = [redact(w) for w in result.get("warnings", [])][:50]
        except Exception as e:  # keep going; one source must not break the rest
            traceback.print_exc()
            error = redact(f"{type(e).__name__}: {e}")

        problems = snap.problems()
        if problems and accept_shrink:
            print(f"    accepted smaller data: {' '.join(problems)}", flush=True)
            problems = []
        least = int(snap.spec.get("min_items", 0))
        if problems:
            snap.restore()
            entry["held"] = True
            held = "New data looked wrong, so the previous data was kept. " + " ".join(problems)
            error = f"{held} ({error})" if error else held
        elif error is None and items is not None and items < least:
            error = f"The step finished but found only {items} records (at least {least} expected)."
    finally:
        snap.close()

    entry["status"] = "error" if error else "ok"
    entry["error"] = error[:500] if error else None
    if error:
        print(f"    {entry['error']}", flush=True)
    else:
        entry["lastSuccess"] = entry["lastAttempt"]
        entry["items"] = items
    return not error


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[], help="run only this fetcher (repeatable)")
    ap.add_argument("--list", action="store_true", help="list fetchers and exit")
    ap.add_argument("--accept-shrink", action="append", default=[], metavar="NAME",
                    help="accept smaller data from this source once (repeatable)")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any fetcher fails")
    args = ap.parse_args()

    fetchers = load_all()
    if args.list:
        for f in fetchers:
            print(f.NAME)
        return 0
    if args.only:
        unknown = set(args.only) - {f.NAME for f in fetchers}
        if unknown:
            print(f"Unknown fetcher(s): {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        fetchers = [f for f in fetchers if f.NAME in args.only]
    else:
        # Fetchers on their own schedule (e.g. money, weekly) run only when named.
        fetchers = [f for f in fetchers if getattr(f, "RUN_BY_DEFAULT", True)]

    meta = read_json("meta.json", default={}) or {}
    meta.setdefault("sources", {})
    failed = []

    for f in fetchers:
        start = time.time()
        print(f"==> {f.NAME}", flush=True)
        entry = meta["sources"].get(f.NAME, {})
        if not run_one(f, entry, f.NAME in args.accept_shrink):
            failed.append(f.NAME)
        entry["seconds"] = round(time.time() - start, 1)
        meta["sources"][f.NAME] = entry
        print(f"    {entry['status']} in {entry['seconds']}s", flush=True)

    meta["lastRun"] = now_iso()
    write_json("meta.json", meta)
    if failed:
        print(f"Failed: {', '.join(failed)}", file=sys.stderr)
    return 1 if (failed and args.strict) else 0


if __name__ == "__main__":
    sys.exit(main())

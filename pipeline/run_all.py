"""Run every data fetcher in order and record status in site/public/data/meta.json.

Usage (from the repo root):
    python pipeline/run_all.py              # run everything except weekly-only fetchers (money)
    python pipeline/run_all.py --only NAME  # run one fetcher (repeatable)
    python pipeline/run_all.py --list       # list fetchers

A failing fetcher is logged and marked "error" in meta.json, but never stops the
others. Exit code is 0 unless --strict is given and something failed.
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import now_iso, read_json, redact, write_json  # noqa: E402
from fetchers import load_all  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[], help="run only this fetcher (repeatable)")
    ap.add_argument("--list", action="store_true", help="list fetchers and exit")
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
        entry["lastAttempt"] = now_iso()
        try:
            result = f.run() or {}
            entry.update(
                status="ok",
                lastSuccess=entry["lastAttempt"],
                items=result.get("items"),
                warnings=[redact(w) for w in result.get("warnings", [])][:50],
                error=None,
            )
        except Exception as e:  # keep going; one source must not break the rest
            failed.append(f.NAME)
            traceback.print_exc()
            entry.update(status="error", error=redact(f"{type(e).__name__}: {e}")[:500])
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

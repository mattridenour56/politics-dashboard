"""Registry of fetchers, run in this order by pipeline/run_all.py.

Each fetcher is a module in this folder with:
    NAME = "short_name"          # key used in meta.json and --only
    def run() -> dict:           # does the work, writes its own JSON files,
                                 # returns {"items": int, "warnings": [str, ...]}
A fetcher that raises is recorded as failed in meta.json; the others still run.

Phase 1 has no real fetchers yet. Later phases add, in order:
    members (Phase 2) -> votes_house, votes_senate, today, bills, major_bills, scoring (Phase 3)
    -> money (Phase 4, weekly) -> news, executive (Phase 6) -> allies (Phase 7)
"""
from importlib import import_module

FETCHER_MODULES: list[str] = [
    # "members",
]


def load_all():
    return [import_module(f"fetchers.{m}") for m in FETCHER_MODULES]

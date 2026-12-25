"""Registry of fetchers, run in this order by pipeline/run_all.py.

Each fetcher is a module in this folder with:
    NAME = "short_name"          # key used in meta.json and --only
    def run() -> dict:           # does the work, writes its own JSON files,
                                 # returns {"items": int, "warnings": [str, ...]}
A fetcher that raises is recorded as failed in meta.json; the others still run.
A fetcher with RUN_BY_DEFAULT = False (money) runs only when named with --only.

Fetchers, in order (later phases add more):
    members (Phase 2) -> votes_house, votes_senate, bills, major_bills, today, meters (Phase 3)
    -> money (Phase 4, weekly) -> bill_news (before major_bills), issues, executive, news (Phase 6)
    -> allies (Phase 7, after issues; reads ai/issue_map.json)
    -> home (Phase 8, right after today)
    -> fairness (Phase 8, last: compares what the others produced)
"""
from importlib import import_module

FETCHER_MODULES: list[str] = [
    "members",
    "votes_house",
    "votes_senate",
    "bills",
    "bill_news",  # news counts per candidate bill (GDELT files); before major_bills so the news rule is fresh
    "major_bills",
    "today",
    "home",       # the few rows the home page shows, so visitors don't download whole vote files
    "money",      # weekly only (RUN_BY_DEFAULT = False); runs before meters so the donor meter is fresh
    "meters",
    "issues",     # bills and votes per tracked issue (config/issues.yaml)
    "allies",     # issue alignment + allies per member, from ai/issue_map.json (Claude monthly task)
    "executive",  # Federal Register actions for the President and cabinet
    "news",       # news links + footage per person (the same GDELT files)
    "fairness",   # scores, promise statuses and coverage by party and chamber; reads the rest, so last
]

# Helper modules in this folder that are not fetchers: votestore (shared vote storage),
# newsutil (news links and de-duplication), gdelt_files (reads GDELT's downloadable files).


def load_all():
    return [import_module(f"fetchers.{m}") for m in FETCHER_MODULES]

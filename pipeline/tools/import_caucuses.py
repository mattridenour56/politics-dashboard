"""One-time import: build config/caucuses.yaml from the Congressional Data Coalition
"Member Data by Faction" spreadsheet (119th Congress sheet).

This is NOT part of the nightly run. config/caucuses.yaml is hand/Claude-maintained
after the first import; rerunning this overwrites it, so it refuses unless --force.

Usage (from the repo root):
    python pipeline/tools/import_caucuses.py [--force] [--xlsx PATH]

Needs: pip install openpyxl
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import CACHE_DIR, CONFIG_DIR, http_get  # noqa: E402

XLSX_URL = (
    "https://congressionaldata.org/wp-content/uploads/2025/12/"
    "Member-Data-by-Faction-117th-119th-Congress.xlsx"
)
SHEET = "Member Data 119"

# Spreadsheet column header -> (id, display name, lean)
COLUMNS = {
    "Blue Dogs": ("blue-dogs", "Blue Dog Coalition", "center-left"),
    "Progressives": ("cpc", "Congressional Progressive Caucus", "left"),
    "New Dems": ("new-dems", "New Democrat Coalition", "center-left"),
    "Problem Solvers": ("problem-solvers", "Problem Solvers Caucus", "bipartisan"),
    "Republican Governance Group / Tuesday Group": ("rgg", "Republican Governance Group", "center-right"),
    "Freedom Caucus": ("freedom-caucus", "House Freedom Caucus", "right"),
    "Main Street Caucus": ("main-street-caucus", "Main Street Caucus", "center-right"),
    "Republican Study Committee": ("rsc", "Republican Study Committee", "right"),
    "The Squad / Justice Democrats": ("squad", "The Squad / Justice Democrats", "left"),
    "Republican Main Street Partnership": ("rmsp", "Republican Main Street Partnership", "center-right"),
}

# Issue caucuses the owner cares about. Empty until the Claude monthly task fills them.
STUBS = [
    ("sportsmen", "Congressional Sportsmen's Caucus", "both", "https://congressionalsportsmen.org/"),
    ("m4a", "Medicare for All Caucus", "house", "https://jayapal.house.gov/"),
    ("second-amendment", "Second Amendment Caucus", "house", None),
    ("climate-solutions", "Climate Solutions Caucus", "house", None),
    ("cbc", "Congressional Black Caucus", "both", "https://cbc.house.gov/"),
    ("chc", "Congressional Hispanic Caucus", "both", "https://chc.house.gov/"),
    ("capac", "Congressional Asian Pacific American Caucus", "both", "https://capac.house.gov/"),
]


def q(s: str | None) -> str:
    if s is None:
        return "null"
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite config/caucuses.yaml")
    ap.add_argument("--xlsx", help="use a local copy of the spreadsheet instead of downloading")
    args = ap.parse_args()

    out = CONFIG_DIR / "caucuses.yaml"
    if out.exists() and not args.force:
        print(f"{out} exists; it is hand-maintained now. Use --force to overwrite.", file=sys.stderr)
        return 1

    import openpyxl  # imported here so the nightly pipeline doesn't need it

    if args.xlsx:
        path = Path(args.xlsx)
    else:
        path = CACHE_DIR / "caucuses" / "factions.xlsx"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            resp = http_get(XLSX_URL)
            path.write_bytes(resp.content)  # type: ignore[union-attr]

    wb = openpyxl.load_workbook(path, read_only=True)
    rows = list(wb[SHEET].iter_rows(values_only=True))
    header, sources, data = rows[0], rows[1], rows[2:]

    lines = [
        "# =============================================================================",
        "# CAUCUSES (hand/Claude-maintained; NOT fetched nightly)",
        "# =============================================================================",
        "# Members are listed by bioguide ID. The pipeline reads this file to tag each",
        "# person with caucus ids (index.json `caucuses`) and to build groups.json.",
        "# Members listed here who are no longer in Congress are ignored with a warning.",
        "#",
        "# Starting roster: the 10 ideological caucuses below were imported on",
        f"# {date.today().isoformat()} by pipeline/tools/import_caucuses.py from the Congressional",
        "# Data Coalition spreadsheet (119th Congress sheet):",
        f"#   {XLSX_URL}",
        "# Each caucus keeps the per-caucus source URL the spreadsheet cites.",
        "#",
        "# Fields:",
        "#   id          short id used in URLs and JSON (never change once published)",
        "#   name        display name",
        "#   chamber     house | senate | both",
        "#   kind        ideological | issue",
        "#   lean        rough ideological position (ideological caucuses only)",
        "#   source_url  where the roster came from (shown on the site as the source link)",
        "#   as_of       when the roster was last checked (YYYY-MM-DD)",
        "#   members     bioguide IDs",
        "# =============================================================================",
        "",
        "caucuses:",
    ]
    for ci, col in enumerate(header):
        if col not in COLUMNS:
            continue
        cid, name, lean = COLUMNS[col]
        members = sorted(
            {
                str(r[10]).strip()
                for r in data
                if r[10] and ci < len(r) and r[ci] and str(r[ci]).strip().lower() == "yes"
            }
        )
        lines += [
            f"  - id: {cid}",
            f"    name: {q(name)}",
            "    chamber: house",
            "    kind: ideological",
            f"    lean: {lean}",
            f"    source_url: {q(sources[ci])}",
            f"    roster_source: {q(XLSX_URL)}",
            '    as_of: "2025-12-01"   # spreadsheet publication month',
            f"    members:   # {len(members)}",
        ]
        lines += [f"      - {m}" for m in members]
        lines.append("")

    lines += [
        "  # ---------------------------------------------------------------------------",
        "  # ISSUE CAUCUSES: empty stubs. The Claude monthly task fills `members` from the",
        "  # caucus's own roster page, sets `source_url` to that page and updates `as_of`.",
        "  # ---------------------------------------------------------------------------",
    ]
    for cid, name, chamber, url in STUBS:
        lines += [
            f"  - id: {cid}",
            f"    name: {q(name)}",
            f"    chamber: {chamber}",
            "    kind: issue",
            f"    source_url: {q(url)}   # TODO(Claude monthly task): confirm roster page",
            "    as_of: null",
            "    members: []   # TODO(Claude monthly task): fill from the caucus roster",
            "",
        ]
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Issue alignment and allies per member (math in pipeline/allies.py and pipeline/scoring.py).

Reads (no downloads): ai/issue_map.json (Claude monthly task), index.json, votes/*-{congress}.json,
bills/{congress}.json, config/issues.yaml, config/caucuses.yaml, config/scoring.yaml -> allies.

Writes (shapes in docs/DATA.md):
  - allies/{id}.json     per member of Congress: alignment + top allies per issue
  - allies/summary.json  alignment scores for every member (compact), party averages per issue
Until ai/issue_map.json exists, only allies/summary.json is written (saying so).
"""
from __future__ import annotations

import allies
import scoring
from common import DATA_DIR, congress_on, eastern_now, load_config, now_iso, read_json, write_json

NAME = "allies"
REPO = "https://github.com/mattridenour56/politics-dashboard/blob/main/"


def run() -> dict:
    warnings: list[str] = []
    cfg = scoring.load_scoring_config()
    now = eastern_now()
    congress = congress_on(now)
    issue_map = read_json("ai/issue_map.json", default=None)
    head = {"generated": now_iso(), "congress": congress, "config": REPO + "config/scoring.yaml",
            "issueMap": "data/ai/issue_map.json"}
    if not issue_map:
        write_json("allies/summary.json", {**head, "issueMapGenerated": None,
                                            "note": "Waiting for the first monthly issue map (ai/issue_map.json) from the Claude task.",
                                            "issues": [], "members": {}}, compact=True)
        warnings.append("ai/issue_map.json not written yet; no alignment or allies computed.")
        return {"items": 0, "warnings": warnings}
    people = [p for p in (read_json("index.json") or {}).get("people", []) if p.get("chamber") in ("house", "senate")]
    # The look-back window (config/scoring.yaml -> allies.window_days) reaches into the Congress before this one.
    vote_files = {f"{ch}-{c}": read_json(f"votes/{ch}-{c}.json", default=None) or {}
                  for c in (congress - 1, congress) for ch in ("house", "senate")}
    bills = {b["id"]: b for c in (congress - 1, congress)
             for b in (read_json(f"bills/{c}.json", default=None) or {}).get("bills") or []}
    if not bills:
        warnings.append(f"bills/{congress}.json missing; cosponsorships not counted.")
    issues_cfg = load_config("issues.yaml").get("issues") or []
    caucuses = load_config("caucuses.yaml").get("caucuses") or []
    unknown = set((issue_map.get("issues") or {})) - {i["id"] for i in issues_cfg}
    if unknown:
        warnings.append(f"ai/issue_map.json has issues not in config/issues.yaml (ignored): {', '.join(sorted(unknown))}")

    per_person, summary = allies.compute(people, issue_map, issues_cfg, vote_files, bills, caucuses, cfg, now.date())
    head["issueMapGenerated"] = issue_map.get("generated")
    for pid, rows in per_person.items():
        # No "generated" time in per-member files: they only change when the numbers do,
        # which keeps the nightly commit small. summary.json carries the time.
        per = {k: v for k, v in head.items() if k != "generated"}
        write_json(f"allies/{pid}.json", {"id": pid, **per, "issues": rows}, compact=True)
    keep = {f"{pid}.json" for pid in per_person} | {"summary.json"}
    for f in (DATA_DIR / "allies").glob("*.json"):
        if f.name not in keep:
            f.unlink()
    write_json("allies/summary.json", {**head, **summary}, compact=True)
    for i in summary["issues"]:
        if not any(i["counted"].values()):
            warnings.append(f"{i['id']}: nothing mapped in the window yet.")
    print("    " + ", ".join(f"{i['id']}: {i['counted']['votes']}v/{i['counted']['bills']}b/{i['counted']['caucuses']}c"
                             for i in summary["issues"]), flush=True)
    return {"items": len(per_person), "warnings": warnings}

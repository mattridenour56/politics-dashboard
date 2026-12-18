"""The validator's history (append-only) rule and schema loading, on made-up files."""
import validate_ai


def test_schemas_load():
    v = validate_ai.validators()
    assert {"promises", "news", "today", "issue_map", "polls", "runlog"} <= set(v)


def _file(progress, text="Cut prescription drug prices"):
    return {"promises": [{"id": "X000001-p1", "text": text, "quote": "q", "source": "s", "snapshotDate": "2024-10-01",
                          "added": "2026-12-18", "progress": progress}]}


def test_history_allows_append():
    rep = validate_ai.Report()
    old = _file([{"date": "2026-12-18", "status": "kept"}])
    new = _file([{"date": "2026-12-18", "status": "kept"}, {"date": "2027-01-18", "status": "kept"}])
    validate_ai.check_history("p.json", new, old, rep)
    assert rep.errors == []


def test_history_blocks_edits_and_deletes():
    rep = validate_ai.Report()
    old = _file([{"date": "2026-12-18", "status": "kept"}])
    validate_ai.check_history("p.json", _file([{"date": "2026-12-18", "status": "broken"}]), old, rep)
    validate_ai.check_history("p.json", _file([{"date": "2026-12-18", "status": "kept"}], text="Something else"), old, rep)
    validate_ai.check_history("p.json", {"promises": []}, old, rep)
    assert len(rep.errors) == 3


def test_schema_rejects_bad_status():
    v = validate_ai.validators()["promises"]
    doc = {"id": "X000001", "name": "X", "generated": "2026-12-18T00:00:00Z", "lastReview": "2026-12-18", "status": "ok",
           "note": None, "campaign": {"election": "2024-11-05", "office": "House", "site": None, "siteSource": None,
                                      "cdxQuery": None, "snapshots": []},
           "promises": [{"id": "X000001-p1", "text": "Lower drug prices for seniors", "quote": "We will cut prices",
                         "source": "https://web.archive.org/web/20241001000000/https://example.com/issues",
                         "snapshotDate": "2024-10-01", "issue": None, "topic": "Health", "added": "2026-12-18",
                         "status": "sort_of", "progress": [{"date": "2026-12-18", "period": {"from": "2025-01-03", "to": "2026-12-18"},
                                                            "status": "sort_of", "summary": "Did some things this year.", "evidence": []}]}]}
    assert any("sort_of" in e.message for e in v.iter_errors(doc))

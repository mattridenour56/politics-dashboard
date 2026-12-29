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


def _promise_file(cycles, retired=0):
    """Made-up promises: `cycles` maps an archived-page date to how many promises came from it."""
    dates = [d for d, n in cycles.items() for _ in range(n)]
    ps = [{"id": f"X000001-p{i}", "text": "Vote for a made-up bill.", "quote": "I will vote for it.",
           "source": "https://web.archive.org/web/20241001000000/https://example.org/", "snapshotDate": d,
           "issue": None, "topic": "Test", "added": "2026-12-28", "status": "no_visible_action",
           "progress": [{"date": "2026-12-28", "period": {"from": "2025-01-03", "to": "2026-12-28"},
                         "status": "no_visible_action", "summary": "Nothing found in this made-up test.", "evidence": []}]}
          for i, d in enumerate(dates, 1)]
    for p in ps[:retired]:
        p["retired"] = {"date": "2026-12-28", "reason": "duplicate"}
    return {"id": "X000001", "name": "Test Person", "generated": "2026-12-28T00:00:00Z", "lastReview": "2026-12-28",
            "status": "ok", "note": None, "promises": ps,
            "campaign": {"election": "2026-11-03", "office": "Test", "site": None, "siteSource": None,
                         "cdxQuery": None, "snapshots": []}}


def _limit_messages(d):
    refs, rep = validate_ai.Refs(), validate_ai.Report()
    validate_ai.check_promises("promises/X000001.json", d, refs, rep)
    return [m for m in rep.errors if "limit" in m], [m for m in rep.warnings if "one campaign" in m]


def test_promise_limits_come_from_config():
    refs = validate_ai.Refs()
    per, total = refs.max_per_campaign, refs.max_promises
    assert (per, total) == (10, 20)
    shape = validate_ai.validators()["promises"]
    full = _promise_file({"2024-10-01": per, "2026-10-01": total - per})
    assert not list(shape.iter_errors(full))
    assert _limit_messages(full) == ([], [])
    # one too many in all; retired ones do not count
    over = _promise_file({"2022-10-01": 1, "2024-10-01": per, "2026-10-01": total - per})
    assert len(_limit_messages(over)[0]) == 1
    freed = _promise_file({"2022-10-01": 1, "2024-10-01": per, "2026-10-01": total - per}, retired=1)
    assert _limit_messages(freed) == ([], []) and not list(shape.iter_errors(freed))
    # too many from one campaign (pages from 2025 and 2026 belong to the 2026 election)
    assert len(_limit_messages(_promise_file({"2025-12-01": 1, "2026-10-01": per}))[1]) == 1

"""Tests that a bill's introduced date is never a cosponsor's sign-on date (made-up inputs)."""
from fetchers import bills as B


def rec(number, **kw):
    return {**B._new_record(119, "HR", number), **kw}


def test_cosponsored_list_item_never_sets_introduced():
    r = rec(1)
    item = {"introducedDate": "2026-08-31", "title": "A Bill", "latestAction": {"actionDate": "2025-04-30", "text": "x"}}
    B._apply_list_item(r, item, cosponsored=True)
    assert r["introduced"] is None and r["title"] == "A Bill" and r["latestAction"]["date"] == "2025-04-30"
    B._apply_list_item(r, {"introducedDate": "2025-04-30"})
    B._apply_list_item(r, item, cosponsored=True)
    assert r["introduced"] == "2025-04-30"


def test_repair_clears_only_doubtful_dates_and_runs_once():
    bills = {"a": rec(1, introduced="2026-08-31", cosponsorsFrom="member-lists"),
             "b": rec(2, introduced="2025-05-01", cosponsorsFrom="congress.gov", detailFetched="2026-12-01"),
             "c": rec(3, introduced="2025-05-02")}
    state = {"memberListsFetched": "2026-12-10", "memberListsDone": ["X"]}
    assert B._repair_introduced(bills, state) == 1
    assert [b["introduced"] for b in bills.values()] == [None, "2025-05-01", "2025-05-02"]
    assert state["memberListsFetched"] is None and "memberListsDone" not in state
    bills["a"]["introduced"] = "2025-04-30"
    assert B._repair_introduced(bills, state) == 0
    assert bills["a"]["introduced"] == "2025-04-30"


def test_bills_without_a_date_are_detailed_first():
    bills = {"a": rec(1, introduced="2025-05-01", cosponsorCount=90),
             "b": rec(2, introduced="2025-05-01", stale=True, updated="2026-12-01"),
             "c": rec(3)}
    assert [b["number"] for b in B._detail_queue(bills)] == [3, 2, 1]


def test_nightly_run_corrects_a_stored_wrong_date(monkeypatch):
    """Whole run with a pretend Congress.gov: sponsor S has the real date, cosponsor C signed on later."""
    stored = {"state": {"listUpdatedThrough": "2026-12-18T00:00:00Z", "memberListsFetched": B.eastern_now().date().isoformat()},
              "bills": [rec(3091, introduced="2026-08-31", cosponsorsFrom="member-lists", cosponsors=["C"], sponsor="S"),
                        # sponsor has left Congress, so only the detail request knows the date
                        rec(50, introduced="2026-08-31", cosponsorsFrom="member-lists", cosponsors=["C"])]}
    people = [{"id": i, "chamber": "house", "party": "D"} for i in ("S", "C")]
    files = {"bills/119.json": stored, "index.json": {"people": people}}
    written = {}

    def item(number, date):
        return {"congress": 119, "type": "HR", "number": str(number), "introducedDate": date}

    def api(path, params=None, **kw):
        if path == "member/S/sponsored-legislation":
            return {"sponsoredLegislation": [item(3091, "2025-04-30")]}
        if path == "member/C/cosponsored-legislation":
            return {"cosponsoredLegislation": [item(3091, "2026-08-31"), item(50, "2026-08-31")]}
        if path == "bill/119/hr/50":
            return {"bill": {"introducedDate": "2025-01-03"}}
        return {}

    monkeypatch.setattr(B, "congress_on", lambda *a: 119)
    monkeypatch.setattr(B, "wrap_up_congress", lambda *a: None)
    monkeypatch.setattr(B, "congress_api_get", api)
    monkeypatch.setattr(B, "read_json", lambda p, default=None: files.get(p, default))
    monkeypatch.setattr(B, "write_json_records", lambda p, head, key, recs: written.update({b["id"]: b["introduced"] for b in recs}))
    monkeypatch.setattr(B, "_fetch_detail", lambda r, w, real=B._fetch_detail: real(r, w) if r["number"] == 50 else None)
    B.run()
    assert written == {"hr3091-119": "2025-04-30", "hr50-119": "2025-01-03"}

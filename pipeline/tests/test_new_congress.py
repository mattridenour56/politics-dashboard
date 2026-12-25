"""The change from one Congress to the next, end to end, on made-up data (fake_web.py).

Four nights are run one after another in a temporary folder: December 2026, January 3, 2027
(nothing has happened yet), a few days in (new members, first votes) and later in January.
"""
from __future__ import annotations

import json
import time as real_time
import types
from datetime import date, datetime

import pytest

import common
import guards
import run_all
import scoring
import validate_ai
from fake_web import FakeWeb, bill, house_xml, person, roster, senate_xml
from fetchers import bills as bills_step, load_all, members, votes_senate
from tools import ai_plan, make_promise_rotation

STEPS = ["members", "votes_house", "votes_senate", "bills", "major_bills", "today", "home", "meters", "issues", "allies", "fairness"]
GONE = [f"H{n:06d}" for n in range(1, 101)]      # 100 House members leave: a big but real-sized turnover
LEFT_SENATOR, NEW_SENATOR = "S000100", "S000900"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Fake clock, web, data folder and cache; `night(when)` runs every step under its guard."""
    mp = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("congress")
    data = root / "data"
    data.mkdir()
    web = FakeWeb()
    clock = {"now": datetime(2026, 12, 20, 23, 0)}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            n = clock["now"]
            return cls(n.year, n.month, n.day, n.hour, n.minute, tzinfo=tz)

    mp.setattr(common, "DATA_DIR", data)
    for f in load_all():
        if hasattr(f, "DATA_DIR"):
            mp.setattr(f, "DATA_DIR", data)
    mp.setattr(common, "CACHE_DIR", root / "cache")
    mp.setattr(common, "datetime", Clock)
    mp.setattr(bills_step, "datetime", Clock)
    mp.setattr(common, "time", types.SimpleNamespace(time=real_time.time, sleep=lambda s: None))
    mp.setattr(common.requests, "get", web.get)
    mp.setattr(members, "_load_yaml", lambda name: json.loads(web._body(members.RAW + name, {})))
    mp.setenv("CONGRESS_API_KEY", "not-a-real-key")
    fetchers = {f.NAME: f for f in load_all()}

    def night(when: datetime) -> dict:
        clock["now"] = when
        # The roster is cached for 6 hours by file age; nights are days apart.
        for f in (root / "cache" / "http").glob("*") if (root / "cache").exists() else []:
            if f.read_bytes().startswith(b"[{"):
                f.unlink()
        meta = {}
        for name in STEPS:
            entry = meta[name] = {}
            run_all.run_one(fetchers[name], entry)
        return meta

    yield types.SimpleNamespace(web=web, data=data, night=night, clock=clock,
                                read=lambda rel: json.loads((data / rel).read_text(encoding="utf-8")))
    mp.undo()


def house_answers(people: list[dict]) -> dict:
    """R says Yea and D says Nay; H000200 never votes."""
    return {p["id"]["bioguide"]: (p["terms"][-1]["party"][0], "Not Voting" if p["id"]["bioguide"] == "H000200" else
                                  "Yea" if p["terms"][-1]["party"] == "Republican" else "Nay")
            for p in people if p["terms"][-1]["type"] == "rep"}


def senate_answers(people: list[dict], lis: dict | None = None) -> dict:
    return {(p["id"].get("lis") or (lis or {})[p["id"]["bioguide"]]): (p["terms"][-1]["party"][0], "Yea")
            for p in people if p["terms"][-1]["type"] == "sen"}


@pytest.fixture(scope="module")
def nights(world):
    """Run the four nights once; keep each night's status and the files the tests look at."""
    web, out = world.web, {}
    keep = ["index.json", "former.json", "home.json", "major_bills.json", "issues.json", "meters.json", "fairness.json", "today.json",
            "allies/summary.json", "people/H000200.json", "people/H000201.json", "people/H000202.json", "people/S000001.json"]

    def snap(name: str, when: datetime) -> None:
        meta = world.night(when)
        files = {rel: world.read(rel) for rel in keep}
        for f in list(world.data.glob("votes/*.json")) + list(world.data.glob("bills/*.json")):
            files[str(f.relative_to(world.data))] = json.loads(f.read_text(encoding="utf-8"))
        out[name] = types.SimpleNamespace(meta=meta, files=files)

    # ---- December 2026: a normal night late in the 119th Congress
    old = roster()
    web.roster = old
    web.committees = [{"type": "house", "name": "Test Committee", "thomas_id": "HSTT", "subcommittees": []}]
    web.membership = {"HSTT": [{"name": "Test", "bioguide": "H000300", "rank": 1, "title": "Chair", "party": "majority"}]}
    for year, session in ((2025, 1), (2026, 2)):
        for roll in range(1, 41):
            web.house[(year, roll)] = house_xml(119, f"{year}-{9 + roll // 20:02d}-{1 + roll % 20:02d}", house_answers(old), f"H R {roll}")
        web.senate[(119, session)] = {n: senate_xml(119, session, f"{year}-{9 + n // 20:02d}-{1 + n % 20:02d}", senate_answers(old))
                                      for n in range(1, 41)}
    for n in range(1, 41):
        web.add_bill(bill(119, "HR", n, f"Made-up Health Care Act {n}", (f"H{200 + n % 4:06d}", "RD"[n % 2 == 0]),
                          [(f"H{300 + i:06d}", "RD"[i % 2 == 0]) for i in range(6)], "Passed/agreed to in House."))
    (world.data / "ai/promises").mkdir(parents=True)
    promise = {"text": "x", "status": "no_visible_action", "snapshotDate": "2026-08-01", "source": "https://example.test/",
               "progress": [{"date": "2026-09-01", "status": "no_visible_action", "summary": "x"}]}
    for pid in ("H000001", "H000201"):
        (world.data / f"ai/promises/{pid}.json").write_text(json.dumps(
            {"id": pid, "name": f"Test {pid}", "lastReview": "2026-12-01", "promises": [{**promise, "id": f"{pid}-{i}"} for i in range(4)]}))
    (world.data / "ai/issue_map.json").write_text(json.dumps({"generated": "2026-12-01T00:00:00Z", "issues": {"healthcare": {
        "bills": [{"id": "hr1-119", "direction": "pro"}], "votes": [{"id": "h119-2-1", "pro": "Y"}], "caucuses": []}}}))
    snap("december", datetime(2026, 12, 20, 23, 0))

    # ---- January 3, 2027: no votes, no bills, roster not updated yet. The 119th's last vote came in late.
    web.house[(2026, 41)] = house_xml(119, "2026-12-31", house_answers(old), "H R 41")
    snap("day_one", datetime(2027, 1, 3, 13, 0))

    # ---- January 8: new roster (one new senator has no Senate ID yet), first votes and bills, no committees
    new = [json.loads(json.dumps(p)) for p in old if p["id"]["bioguide"] not in GONE + [LEFT_SENATOR]]
    for p in new:
        if p["terms"][-1]["type"] == "rep":
            p["terms"].append({**p["terms"][-1], "start": "2027-01-03", "end": "2029-01-03"})
    for i, p in enumerate(q for q in old if q["id"]["bioguide"] in GONE):
        t = p["terms"][-1]
        new.append(person(f"N{i + 1:06d}", "rep", t["state"], "D", "2027-01-03", t["district"]))
    new.append(person(NEW_SENATOR, "sen", old[-1]["terms"][-1]["state"], "D", "2027-01-03"))
    web.roster, web.committees, web.membership = new, web.committees, {}
    for roll in range(1, 3):
        web.house[(2027, roll)] = house_xml(120, "2027-01-07", house_answers(new), "H R 1")
    web.senate[(120, 1)] = {1: senate_xml(120, 1, "2027-01-07", senate_answers(new, {NEW_SENATOR: "S900"}))}
    web.add_bill(bill(120, "HR", 1, "New Health Care Act", ("H000202", "D"), [("H000301", "R")], "Passed/agreed to in House.", "2027-01-07"))
    b = web.bills[119][("HR", 7)]
    b.update(updateDate="2027-01-06", latestAction={"actionDate": "2027-01-06", "text": "Became Public Law No: 119-99."}, laws=[{"number": "119-99"}])
    snap("first_week", datetime(2027, 1, 8, 23, 0))

    # ---- January 20: the new senator's ID is known; one member who left is back
    for p in new:
        if p["id"]["bioguide"] == NEW_SENATOR:
            p["id"]["lis"] = "S900"
    new[:] = [p for p in new if p["id"]["bioguide"] != "N000100"] + [person("H000100", "rep", "CA", "D", "2027-01-15", 99)]
    snap("later", datetime(2027, 1, 20, 23, 0))
    return out


def test_no_step_fails_or_is_held_back_on_any_night(nights):
    bad = {(n, step): e["error"] for n, r in nights.items() for step, e in r.meta.items() if e["status"] != "ok" or e["held"]}
    assert bad == {}


def test_day_one_files_are_there_and_empty(nights):
    f = nights["day_one"].files
    assert f["bills/120.json"]["bills"] == [] and f["votes/house-120.json"]["votes"] == [] and f["votes/senate-120.json"]["votes"] == []
    assert f["major_bills.json"]["congress"] == 120 and f["major_bills.json"]["bills"] == []
    assert all(i["bills"] == [] for i in f["issues.json"]["issues"])
    assert f["home.json"]["missed"] == {"since": "2027-01-03", "rollCalls": 0, "members": []}
    assert f["index.json"]["congress"] == 119      # the public roster is a few days behind, and the site says so
    assert any("still lists the 119th" in w for w in nights["day_one"].meta["members"]["warnings"])


def test_old_votes_are_not_mistaken_for_new_ones(nights):
    """senate.gov answers with the last session's list until the new one has a vote."""
    assert not nights["day_one"].meta["votes_senate"]["warnings"]
    assert [v["id"] for v in nights["first_week"].files["votes/senate-120.json"]["votes"]] == ["s120-1-1"]


def test_old_congress_is_finished_and_stays_whole(nights):
    assert len(nights["december"].files["votes/house-119.json"]["votes"]) == 80
    assert nights["day_one"].files["votes/house-119.json"]["votes"][-1]["id"] == "h119-2-41"
    assert len(nights["later"].files["votes/house-119.json"]["votes"]) == 81
    assert len(nights["later"].files["bills/119.json"]["bills"]) == 40
    assert {b["id"]: b["stage"] for b in nights["later"].files["bills/119.json"]["bills"]}["hr7-119"] == "became_law"


def test_vote_with_an_unknown_new_senator_is_read_again(nights):
    first = nights["first_week"].files["votes/senate-120.json"]["votes"][0]
    assert first["unmatched"] == ["S900"]
    f = nights["later"].files["votes/senate-120.json"]
    assert "unmatched" not in f["votes"][0] and len(f["votes"]) == 1
    col = [m["id"] for m in f["members"]].index(NEW_SENATOR)
    assert f["votes"][0]["positions"][col] == "Y"


def test_people_who_left_and_came_back(nights):
    now = {p["id"] for p in nights["first_week"].files["index.json"]["people"]}
    former = {p["id"]: p for p in nights["first_week"].files["former.json"]["people"]}
    assert set(former) == set(GONE) | {LEFT_SENATOR} and not now & set(former)
    assert former["H000001"]["lastSeen"] == "2027-01-08" and former["H000001"]["name"] == "Test H000001"
    assert "H000100" not in {p["id"] for p in nights["later"].files["former.json"]["people"]}
    assert "N000100" in {p["id"] for p in nights["later"].files["former.json"]["people"]}


def test_promise_file_of_someone_who_left_is_kept(world, nights):
    assert (world.data / "ai/promises/H000001.json").exists()


def test_scores_carry_over_january_third(nights):
    dec, jan = (nights[n].files["meters.json"] for n in ("december", "day_one"))
    assert jan["congress"] == 120 and jan["voteFiles"] == [120, 119] and jan["effectivenessCongress"] == 119
    for meter in ("attendance", "partyLine", "effectiveness"):
        assert jan["members"]["H000202"][meter] is not None and jan["members"]["H000202"][meter] == dec["members"]["H000202"][meter]
    assert jan["members"]["H000200"]["attendance"] == 0


def test_member_file_says_which_congress(nights):
    p = nights["day_one"].files["people/H000202.json"]
    assert p["votes"] is None and p["legislation"]["congress"] == 120 and p["legislation"]["sponsored"] == []
    assert p["previousCongress"]["congress"] == 119 and p["previousCongress"]["votes"]["held"] == 81
    assert len(p["previousCongress"]["sponsored"]) == 10
    assert p["meters"]["effectiveness"]["explanation"].startswith("In the 119th Congress: ")
    p = nights["first_week"].files["people/H000202.json"]
    assert p["votes"]["congress"] == 120 and p["votes"]["held"] == 2 and p["legislation"]["sponsoredCount"] == 1


def test_new_members_have_no_scores_instead_of_bad_ones(world, nights):
    p = world.read("people/N000001.json")
    assert "previousCongress" not in p
    assert all(m["score"] is None for k, m in p["meters"].items() if isinstance(m, dict))


def test_new_campaign_promises_are_not_counted_as_silence_at_once(nights):
    """Before the new term the same four promises scored low; just after it begins they wait."""
    assert nights["december"].files["people/H000201.json"]["meters"]["promiseAdherence"]["score"] is not None
    m = nights["first_week"].files["people/H000201.json"]["meters"]["promiseAdherence"]
    assert m["score"] is None and m["inputs"]["tooNewToJudge"] == 4


def test_fairness_names_the_party_in_control_per_congress(nights):
    dec, new = (nights[n].files["fairness.json"]["control"] for n in ("december", "first_week"))
    assert dec[0] == {"congress": 119, "house": "R", "senate": "R"}
    assert new == [{"congress": 120, "house": "D", "senate": "R"}, {"congress": 119, "house": "R", "senate": "R"}]


def test_claude_task_helpers_read_across_the_change(world, nights, monkeypatch):
    monkeypatch.setattr(ai_plan, "today_eastern", lambda: date(2027, 1, 20))
    a = ai_plan.activity("H000202", "2026-11-01", None)
    assert {v["id"].split("-")[0] for v in a["votes"]} == {"h119", "h120"}
    assert "hr1-120" in {b["id"] for b in a["sponsored"]}


def test_validator_accepts_a_summary_that_names_someone_who_just_left(world, nights, monkeypatch):
    monkeypatch.setattr(validate_ai, "DATA_DIR", world.data)
    refs = validate_ai.Refs()
    assert "H000001" in refs.former and "H000001" not in refs.people


# --------------------------------------------------------------------------- small pieces

def test_congress_dates():
    assert [common.congress_on(d) for d in ("2027-01-02", "2027-01-03", "2028-01-02", "2029-01-03")] == [119, 120, 120, 121]
    assert common.congress_start(120) == date(2027, 1, 3)
    assert common.wrap_up_congress(datetime(2027, 1, 3)) == 119
    assert common.wrap_up_congress(datetime(2027, 6, 1)) is None and common.wrap_up_congress(datetime(2026, 12, 31)) is None
    assert [common.ordinal(n) for n in (111, 119, 120, 121, 122, 123)] == ["111th", "119th", "120th", "121st", "122nd", "123rd"]


def test_unusable_page_is_never_cached_and_a_cached_one_is_asked_for_again(tmp_path, monkeypatch):
    answers = [b"<html>not available</html>", b"<roll_call_vote/>"]

    def get(url, **kw):
        r = common.requests.Response()
        r.url, r.status_code, r._content = url, 200, answers[0]
        return r

    monkeypatch.setattr(common, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(common.requests, "get", get)
    ask = lambda usable: common.http_get("https://example.test/v.xml", min_interval=0, cache_hours=99, usable=usable)  # noqa: E731
    ask(votes_senate.is_vote_file)
    assert not list(tmp_path.rglob("*.*")) and not list((tmp_path / "http").glob("*") if (tmp_path / "http").exists() else [])
    ask(None)                                  # an older version of this code saved such a page
    answers.pop(0)
    assert ask(votes_senate.is_vote_file).content == b"<roll_call_vote/>"
    assert ask(votes_senate.is_vote_file) == b"<roll_call_vote/>"


def test_speaker_votes_are_left_out_only_while_speaker():
    from fetchers.meters import as_speaker
    p = {"speakerTerms": [{"start": "2023-10-25", "end": "2027-01-03"}]}
    assert as_speaker(p, "2026-05-01") and not as_speaker(p, "2027-02-01") and not as_speaker({}, "2026-05-01")


def test_grace_ends_and_never_covers_older_promises():
    cfg = scoring.load_scoring_config()
    row = lambda made: {"status": "no_visible_action", "snapshotDate": made, "progress": [{}]}  # noqa: E731
    recent, old = [row("2026-08-01")] * 4, [row("2024-08-01")] * 4
    assert scoring.promise_adherence(recent, cfg, date(2027, 2, 1), "2027-01-03")["score"] is None
    assert scoring.promise_adherence(recent, cfg, date(2027, 9, 1), "2027-01-03")["score"] is not None
    assert scoring.promise_adherence(old, cfg, date(2027, 2, 1), "2027-01-03")["score"] is not None


def test_rotation_keeps_everyones_day():
    people = [{"id": i} for i in "abxyz"]
    days = make_promise_rotation.keep_days(people, 3, {1: ["a", "gone"], 2: ["b"], 3: []})
    assert [p["id"] for p in days[1]][0] == "a" and [p["id"] for p in days[2]][0] == "b"
    assert sorted(p["id"] for d in days.values() for p in d) == sorted("abxyz")
    assert max(map(len, days.values())) - min(map(len, days.values())) <= 1

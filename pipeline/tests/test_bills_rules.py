"""Tests for bill stage guessing, major-bill rules and vote parsing helpers (made-up inputs)."""
from fetchers.bills import final_stage, stage_from_action
from fetchers.major_bills import reasons_for
from fetchers.votestore import code_for, parse_bill_ref


def test_stage_from_action():
    assert stage_from_action("Referred to the House Committee on Ways and Means.", "HR") == "introduced"
    assert stage_from_action("Subcommittee Hearings Held", "HR") == "committee_action"
    assert stage_from_action("Placed on the Union Calendar, Calendar No. 12.", "HR") == "reported"
    assert stage_from_action("Received in the Senate and Read twice and referred to the Committee on Finance.", "HR") == "passed_one_chamber"
    assert stage_from_action("Passed Senate without amendment by Unanimous Consent.", "HR") == "passed_both"
    assert stage_from_action("Passed Senate without amendment by Unanimous Consent.", "S") == "passed_one_chamber"
    assert stage_from_action("Presented to President.", "S") == "passed_both"
    assert stage_from_action("Became Public Law No: 119-21.", "HR") == "became_law"
    assert stage_from_action("anything", "HR", laws=["119-1"]) == "became_law"
    assert stage_from_action("Referred to the House Committee on Agriculture.", "S") == "passed_one_chamber"


def test_final_stage_uses_votes():
    rec = {"type": "HR", "latestAction": {"text": "Referred to the House Committee on X."}}
    assert final_stage(rec, {"house"}) == "passed_one_chamber"
    assert final_stage(rec, {"house", "senate"}) == "passed_both"
    assert final_stage({"type": "HRES", "latestAction": None}, {"house"}) == "passed_one_chamber"


def test_major_bill_reasons():
    cfg = {"rules": {"any_floor_vote": True, "min_cosponsors": 3, "min_news_mentions": 20, "became_law": True},
           "exclude_title_keywords": ["post office"],
           "floor_vote_exclude_title_keywords": ["Providing for consideration of"]}
    assert reasons_for({"title": "A", "floorVotes": ["h1"], "cosponsorCount": 0}, cfg) == ["floor_vote"]
    assert reasons_for({"title": "Providing for consideration of H.R. 1", "floorVotes": ["h1"]}, cfg) == []
    assert reasons_for({"title": "A post office", "cosponsorCount": 5}, cfg) == []
    assert reasons_for({"title": "A", "cosponsorCount": 5, "stage": "became_law"}, cfg) == ["cosponsors", "became_law"]
    assert reasons_for({"title": "A"}, cfg, news_mentions=None) == []      # news unknown -> not met
    assert reasons_for({"title": "A"}, cfg, news_mentions=25) == ["news"]


def test_vote_helpers():
    assert [code_for(x) for x in ("Yea", "Aye", "No", "Nay", "Present", "Not Voting", "Jeffries", "Guilty")] == \
        ["Y", "Y", "N", "N", "P", "V", "O", "Y"]
    assert parse_bill_ref("H R 1234", 119)["id"] == "hr1234-119"
    assert parse_bill_ref("S.J.Res. 7", 119)["label"] == "S.J.Res. 7"
    assert parse_bill_ref("H CON RES 3", 119)["url"].endswith("/119th-congress/house-concurrent-resolution/3")
    assert parse_bill_ref("QUORUM", 119) is None
    assert parse_bill_ref("PN12-1", 119) is None

"""Tests for news de-duplication, video flags, bill titles and issue matching (made-up inputs)."""
from fetchers import gdelt_files as gf
from fetchers.bill_news import clean_title, count_mentions, countable, pick_title, record
from fetchers.executive import keep_notice, to_item
from fetchers.issues import keyword_pattern, matches
from fetchers.news import news_name, role_word
from fetchers.newsutil import canonical_url, is_google_link, is_video, merge_items, pick_items, similar_titles


def test_canonical_url():
    assert canonical_url("https://www.example.com/a/b/?utm_source=x&id=3#top") == "https://example.com/a/b?id=3"
    assert canonical_url("http://example.com/a/amp") == canonical_url("https://www.example.com/a")


def test_video_flags():
    assert is_video("https://www.youtube.com/watch?v=abc")
    assert is_video("https://www.c-span.org/program/x/123")
    assert is_video("https://www.cnn.com/videos/politics/2026/12/01/x")
    assert is_video("https://example.com/x", "WATCH: Senator speaks on floor")
    assert not is_video("https://example.com/politics/story", "Senator says watchdog report is wrong")


def test_similar_titles():
    assert similar_titles("Sanders unveils new bill on wages", "Sanders Unveils New Bill on Wages!", 0.8)
    assert similar_titles("Sanders unveils a new bill to raise the minimum wage", "Sanders unveils a new bill to raise the", 0.8)
    assert not similar_titles("Sanders unveils wage bill", "Cruz blocks border bill", 0.8)


def item(url, title, date, **kw):
    return {"url": url, "title": title, "outlet": None, "domain": url.split("/")[2], "date": date, "video": False,
            "found": ["gdelt"], **kw}


def test_merge_items():
    out = merge_items([
        item("https://paper.com/x-wins?utm_source=a", "Senator X wins vote", "2026-12-10T09:00:00Z"),
        item("https://paper.com/x-wins", "Different headline entirely here", "2026-12-09T09:00:00Z", outlet="The Paper"),
        item("https://other.com/y", "Another story", "2026-12-11T09:00:00Z", video=True)], 0.8)
    assert [o["url"] for o in out] == ["https://other.com/y", "https://paper.com/x-wins?utm_source=a"]
    assert out[1]["outlet"] == "The Paper" and out[1]["date"] == "2026-12-09T09:00:00Z"


def test_pick_items_spreads_days_and_prefers_headlines():
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima".split()
    busy = [item(f"https://a.com/{w}", f"{w} report about {w} things", f"2026-12-20T{i:02d}:00:00Z") for i, w in enumerate(words)]
    quiet = item("https://b.com/q", "Council meets on quiet matters", "2026-12-02T00:00:00Z")
    named = item("https://c.com/n", "Sanders visits a farm", "2026-12-01T00:00:00Z")
    out = pick_items(busy + [quiet, named], "Sanders", 4, 0.8)
    assert len(out) == 4 and {"https://b.com/q", "https://c.com/n"} <= {o["url"] for o in out}
    assert [o["date"] for o in out] == sorted((o["date"] for o in out), reverse=True)
    same = [item(f"https://s{i}.com/x", "The same wire story", f"2026-12-0{i}T00:00:00Z") for i in range(1, 5)]
    [one] = pick_items(same, "Sanders", 80, 0.8)
    assert one["date"] == "2026-12-01T00:00:00Z"
    assert pick_items([], "Sanders", 80, 0.8) == []


def test_google_links():
    assert is_google_link("https://news.google.com/rss/articles/1")
    assert not is_google_link("https://notgoogle.com/a") and not is_google_link("https://thehill.com/google.com")


SANDERS = {"id": "S1", "name": "Bernard Sanders", "first": "Bernard", "nickname": "Bernie", "last": "Sanders",
           "chamber": "senate", "role": "Senator", "state": "VT"}
WEBSTER = {"id": "W1", "name": "Daniel Webster", "first": "Daniel", "last": "Webster", "chamber": "house",
           "role": "Representative", "state": "FL"}
RUBIO = {"id": "sos", "name": "Marco Rubio", "chamber": "executive", "role": "Secretary of State"}


def gkg(url="https://www.paper.com/a", persons="", names="", themes="", places="", title="A story about the Senate", extra=""):
    row = [""] * 27
    row[3], row[4], row[8], row[10], row[12], row[23] = "paper.com", url, themes, places, persons, names
    row[26] = f"{extra}<PAGE_TITLE>{title}</PAGE_TITLE>"
    return "\t".join(row)


def boil(line, people=(SANDERS, WEBSTER, RUBIO), strict=("W1",)):
    return gf.boil_down(line, "20261224180000", gf.name_table(people, {}, strict)[0])


def test_names():
    assert gf.norm("Ben Ray Luj\u00e1n") == "ben ray lujan" and gf.norm("Robert F. Kennedy, Jr.") == "robert f kennedy"
    assert news_name(SANDERS, {}) == "Bernie Sanders"
    assert news_name({"id": "x", "name": "Donald J. Trump"}, {}) == "Donald Trump"
    assert news_name({"id": "x", "name": "Robert F. Kennedy, Jr."}, {"x": "RFK Jr."}) == "RFK Jr."
    assert role_word(SANDERS) == "Senator" and role_word(RUBIO) == "Secretary"
    assert role_word({"chamber": "executive", "role": "Attorney General"}) == '"Attorney General"'
    table, warnings = gf.name_table([SANDERS, {**SANDERS, "id": "S2"}], {})
    assert table == {} and warnings                      # two people, one name: neither is guessed


def test_people_need_name_and_job_title():
    [s] = boil(gkg(persons="Bernie Sanders,120", themes="TAX_FNCACT_SENATOR,100"))
    assert s["people"] == ["S1"] and s["url"] == "https://www.paper.com/a" and s["domain"] == "paper.com"
    assert boil(gkg(persons="Bernie Sanders,120", themes="TAX_FNCACT_SECRETARY,100")) == []
    [s] = boil(gkg(names="Sen Bernie Sanders,120"))      # the title is part of the name
    assert s["people"] == ["S1"]
    assert boil(gkg(names="Mayor Bernie Sanders,120")) == []
    [s] = boil(gkg(persons="Marco Rubio,5", themes="TAX_FNCACT_SECRETARY_OF_STATE,1"))
    assert s["people"] == ["sos"]


def test_everyday_names_and_headline_words():
    murphy = {"id": "M1", "name": "Christopher Murphy", "first": "Christopher", "last": "Murphy", "chamber": "senate"}
    vance = {"id": "vp", "name": "JD Vance", "chamber": "executive", "role": "Vice President of the United States"}
    [s] = boil(gkg(names="Chris Murphy,3", themes="TAX_FNCACT_SENATORS,1"), [murphy])   # only in the second name list
    assert s["people"] == ["M1"]
    assert boil(gkg(names="Ryan Chris Murphy,3", themes="TAX_FNCACT_SENATORS,1"), [murphy]) == []
    table, _ = gf.name_table([vance], {}, (), {"vp": "Vance"})
    row = gkg(themes="TAX_FNCACT_VICE_PRESIDENT,1", title="Vance visits a steel plant")
    assert gf.boil_down(row, "20261224180000", table)[0]["people"] == ["vp"]
    assert gf.boil_down(gkg(title="Vance visits a steel plant"), "20261224180000", table) == []
    assert gf.boil_down(gkg(themes="TAX_FNCACT_VICE_PRESIDENT,1"), "20261224180000", table) == []


def test_short_first_names():
    def keys(first, last, **kw):
        return set(gf.name_table([{"id": "x", "name": f"{first} {last}", "first": first, "last": last, "chamber": "house", **kw}], {})[0])
    for first, last, short in (("Jefferson", "Van Drew", "jeff van drew"), ("Jennifer", "Kiggans", "jen kiggans"),
                               ("Gilbert", "Cisneros", "gil cisneros"), ("Abraham", "Hamadeh", "abe hamadeh"),
                               ("Jerrold", "Nadler", "jerry nadler"), ("Herbert", "Conaway", "herb conaway")):
        assert short in keys(first, last)
    nunn = keys("Zachary (Zach)", "Nunn")                # the roster writes some first names this way
    assert {"zachary nunn", "zach nunn"} <= nunn
    assert news_name({"id": "n", "first": "Zachary (Zach)", "last": "Nunn"}, {}) == "Zach Nunn"
    two = [{"id": i, "name": f"{f} Jackson", "first": f, "last": "Jackson", "chamber": "house"}
           for i, f in (("a", "Jefferson"), ("b", "Jeffrey"))]
    table, warnings = gf.name_table(two, {})
    assert "jeff jackson" not in table and "jefferson jackson" in table and warnings   # a shared short name is not guessed


def test_names_gdelt_cuts_at_an_accent():
    assert gf.cut_names("Nanette Barrag\u00e1n") == {"Nanette Barrag", "Nanette Barraga"}
    assert gf.cut_names("Pablo Jos\u00e9 Hern\u00e1ndez") == {"Pablo Jos", "Pablo Jose"}
    for too_short in ("Linda S\u00e1nchez", "Jes\u00fas Garc\u00eda", "Andr\u00e9 Carson", "Bernie Sanders", "Jo Ann \u00c1vila"):
        assert gf.cut_names(too_short) == set()
    barragan = {"id": "B1", "name": "Nanette Diaz Barrag\u00e1n", "first": "Nanette", "last": "Barrag\u00e1n", "chamber": "house"}
    for name in ("Nanette Barrag", "Nanette Barragan"):
        [s] = boil(gkg(persons=f"{name},9", themes="TAX_FNCACT_CONGRESSWOMAN,1"), [barragan])
        assert s["people"] == ["B1"]
    assert boil(gkg(persons="Luis Barrag,9", themes="TAX_FNCACT_CONGRESSWOMAN,1"), [barragan]) == []


def test_strict_people_need_their_state():
    row = dict(persons="Daniel Webster,9", themes="TAX_FNCACT_CONGRESSMAN,1")
    assert boil(gkg(**row, places="2#Vermont, United States#US#USVT##44#-72#VT#5")) == []
    assert len(boil(gkg(**row, places="2#Florida, United States#US#USFL##27#-81#FL#5"))) == 1
    pablo = {"id": "H1", "name": "Pablo Jos\u00e9 Hern\u00e1ndez", "chamber": "house", "role": "Resident Commissioner", "state": "PR"}
    row = dict(persons="Pablo Hernandez,9", themes="TAX_FNCACT_REPRESENTATIVE,1")
    assert boil(gkg(**row, places="1#Spain#SP#SP##40#-4#SP#5"), [pablo], ("H1",)) == []
    row = dict(persons="Pablo Jos,9", themes="TAX_FNCACT_REPRESENTATIVE,1")
    assert len(boil(gkg(**row, places="1#Puerto Rico#RQ#RQ##18#-66#RQ#5"), [pablo], ("H1",))) == 1


def test_headlines_and_dates():
    row = dict(persons="Bernie Sanders,1", themes="TAX_FNCACT_SENATOR,1")
    pub = "<PAGE_PRECISEPUBTIMESTAMP>{}</PAGE_PRECISEPUBTIMESTAMP>"
    [s] = boil(gkg(**row, title="Sanders&#x2019;s plan &amp; the vote - The Paper", extra=pub.format("20261224150000")))
    assert s["title"] == "Sanders\u2019s plan & the vote" and s["outlet"] == "The Paper" and s["date"] == "2026-12-24T15:00:00Z"
    [s] = boil(gkg(**row, title="Senate passes bill to avert shutdown | National News | News", url="https://www.paper.com:443/a"))
    assert s["title"] == "Senate passes bill to avert shutdown" and s["domain"] == "paper.com"
    [s] = boil(gkg(**row, title="Sanders wins big - and loses", extra=pub.format("20270101000000")))
    assert s["title"] == "Sanders wins big - and loses" and s["date"] == "2026-12-24T18:00:00Z"  # never in the future
    assert boil(gkg(**row, title="The Paper")) == []       # a site name is not a headline
    assert boil(gkg(**row, title="\u7f8e\u570b\u653f \u7d93\u5099 \u5fd8\u9304 abc")) == []
    assert gf.boil_down("not\ta\tGDELT\trow\n", "20261224180000", {}) == []


def test_stamps():
    from datetime import datetime, timezone
    s = gf.stamps(datetime(2026, 12, 25, 7, 20, tzinfo=timezone.utc), 1)
    assert s[0] == "20261225064500" and s[1] == "20261225063000" and len(s) == 96


def test_load_keeps_old_data_when_gdelt_is_down(tmp_path, monkeypatch):
    import pytest
    from datetime import datetime, timedelta, timezone
    monkeypatch.setattr(gf, "CACHE_DIR", tmp_path)
    now = datetime(2026, 12, 25, 7, 20, tzinfo=timezone.utc)
    cfg = {"max_minutes_per_run": 0}                      # no time: nothing is downloaded
    with pytest.raises(RuntimeError):
        gf.load([SANDERS], cfg, 3, now)
    import gzip
    import json
    path = gf._path(gf.stamps(now, 1)[0])
    path.parent.mkdir(parents=True)
    path.write_bytes(gzip.compress(json.dumps([{"title": "x"}]).encode()))
    old = gf._path((now - timedelta(days=9)).strftime("%Y%m%d%H%M%S"))
    old.write_bytes(b"")
    older_rules = tmp_path / "gdelt" / "v0"
    older_rules.mkdir()
    got = gf.load([SANDERS], cfg, 3, now)
    assert got["files"] == 1 and got["expected"] == 288 and got["stories"] == [{"title": "x"}] and got["warnings"]
    assert not old.exists()                               # past the window
    assert not older_rules.exists()                       # made with older matching rules


def test_bill_counts():
    [s] = boil(gkg(names="Senate Chip Security Act,5;Hunger Relief,7", themes="TAX_FNCACT_LAWMAKERS,1"))
    assert s["bills"] == ["senate chip security act"]
    assert boil(gkg(names="Mental Health Act,5", themes="TAX_FNCACT_MINISTER,1", places="1#India#IN#IN##20#77#IN#5")) == []
    assert boil(gkg(names="Mental Health Act,5", places="2#Ohio, United States#US#USOH##40#-82#OH#5"))[0]["bills"]
    stories = [{"title": t, "bills": b} for t, b in (
        ("House passes chip bill", ["senate chip security act", "chip security act"]), ("House Passes Chip Bill!", ["chip security act"]),
        ("Another chip story", ["chip security act"]), ("Water news", ["sam graves water resources development act"]))]
    names = {"chip security act", "water resources development act", "sam graves water resources development act"}
    counts = count_mentions(stories, names)
    assert counts == {"chip security act": 2, "sam graves water resources development act": 1}


def test_bills_that_cannot_be_counted_are_null_not_zero():
    assert countable("Chip Security Act") and countable("Anti-Money Laundering Act")
    for t in ("SAVE America Act", "Right to Worship Act", "Veterans 2nd Amendment Protection Act", None,
              "Farm, Food, and National Security Act"):
        assert not countable(t)
    assert not countable("Epstein Files Transparency Act II") and gf.plain("Some Act II") == "some act ii"
    titles = {"a": "Chip Security Act", "b": "SAVE America Act", "c": None, "d": "Quiet Act"}
    counts = {"chip security act": 7, "save america act": 2}

    def row(i, partial=False, c=counts):
        r = record(i, titles, c, partial, 30)
        return r["count"], r.get("capped"), "note" in r
    assert row("a") == (7, False, False) and row("a", partial=True) == (7, True, False)
    assert row("b") == (2, True, False) and row("b", c={}) == (None, False, True)
    assert row("c") == (None, False, True)
    assert row("d") == (0, False, False) and row("d", partial=True) == (None, False, True)
    assert row("not looked up") == (None, None, True)


def test_bill_titles():
    titles = [
        {"titleType": "Short Titles as Enacted for portions of this bill", "title": "FEHB Protection Act of 2025"},
        {"titleType": "Short Title(s) as Introduced", "title": "Some Act of 2025"},
        {"titleType": "Popular Titles", "title": "One Big Beautiful Bill Act"},
    ]
    assert pick_title(titles) == "One Big Beautiful Bill Act"
    assert pick_title(titles[:2]) == "Some Act"
    assert pick_title([{"titleType": "Display Title", "title": "To amend..."}]) is None
    assert clean_title("Laken Riley Act of 2025.") == "Laken Riley Act"


def test_issue_matching():
    issue = {"policy_areas": ["Crime and Law Enforcement"]}
    pats = {"inc": keyword_pattern(["gun", "firearm", "ai "]), "exc": keyword_pattern(["gunnison"])}
    assert matches(issue, "To regulate firearms dealers", "Crime and Law Enforcement", pats)
    assert matches(issue, "Gun safety act", None, pats)                      # no policy area yet: passes
    assert not matches(issue, "Gun safety act", "Health", pats)              # wrong policy area
    assert not matches(issue, "Work has begun on the dam", None, pats)       # word start only
    assert not matches(issue, "Gunnison sage-grouse", None, pats)            # excluded word
    assert matches(issue, "Rules for AI chatbots", None, pats)
    assert not matches(issue, "Disaster aid", None, pats)                     # "ai " is a whole word


def test_executive_items():
    d = {"type": "Rule", "title": "Airworthiness Directives; Boeing", "document_number": "1", "publication_date": "2026-12-01",
         "agencies": [{"name": "FAA"}], "html_url": "u"}
    it = to_item(d, ("airworthiness directives",))
    assert it["kind"] == "final_rule" and it["routine"] is True and it["agencies"] == ["FAA"]
    p = to_item({"type": "Presidential Document", "subtype": "Executive Order", "title": "T", "document_number": "2"})
    assert p["kind"] == "executive_order" and p["kindText"] == "Executive order" and p["routine"] is False
    assert keep_notice({"title": "Policy Statement on X"}, ["policy statement"])
    assert keep_notice({"title": "Meeting", "significant": True}, [])
    assert not keep_notice({"title": "Meeting notice"}, ["guidance"])

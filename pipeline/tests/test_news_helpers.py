"""Tests for news de-duplication, video flags, bill titles and issue matching (made-up inputs)."""
from fetchers.bill_news import clean_title, pick_title
from fetchers.executive import keep_notice, to_item
from fetchers.issues import keyword_pattern, matches
from fetchers.news import news_name, queries_for, rotation_group
from fetchers.newsutil import canonical_url, is_video, merge_items, parse_google_rss, similar_titles


def test_canonical_url():
    assert canonical_url("https://www.example.com/a/b/?utm_source=x&id=3#top") == "https://example.com/a/b?id=3"
    assert canonical_url("http://example.com/a/amp") == canonical_url("https://www.example.com/a")


def test_video_flags():
    assert is_video("https://www.youtube.com/watch?v=abc")
    assert is_video("https://www.c-span.org/program/x/123")
    assert is_video("https://www.cnn.com/videos/politics/2026/12/01/x")
    assert is_video("https://news.google.com/rss/articles/abc", "Story", "https://www.youtube.com")
    assert is_video("https://example.com/x", "WATCH: Senator speaks on floor")
    assert not is_video("https://example.com/politics/story", "Senator says watchdog report is wrong")


def test_similar_titles():
    assert similar_titles("Sanders unveils new bill on wages", "Sanders Unveils New Bill on Wages!", 0.8)
    assert similar_titles("Sanders unveils a new bill to raise the minimum wage", "Sanders unveils a new bill to raise the", 0.8)
    assert not similar_titles("Sanders unveils wage bill", "Cruz blocks border bill", 0.8)


def test_merge_items_keeps_direct_link():
    items = [
        {"url": "https://news.google.com/rss/articles/xyz", "title": "Senator X wins vote", "outlet": "The Paper",
         "domain": "paper.com", "date": "2026-12-10T10:00:00Z", "video": False, "found": ["google"]},
        {"url": "https://paper.com/x-wins?utm_source=a", "title": "Senator X wins vote", "outlet": None,
         "domain": "paper.com", "date": "2026-12-10T09:00:00Z", "video": False, "found": ["gdelt"]},
        {"url": "https://paper.com/x-wins", "title": "Different headline entirely here", "outlet": None,
         "domain": "paper.com", "date": "2026-12-09T09:00:00Z", "video": False, "found": ["gdelt"]},
        {"url": "https://other.com/y", "title": "Another story", "outlet": None, "domain": "other.com",
         "date": "2026-12-11T09:00:00Z", "video": True, "found": ["gdelt"]},
    ]
    items.append({"url": "https://z.com/1", "title": "Z story", "outlet": "https://www.z.com/", "domain": "z.com",
                  "date": "2026-12-01T00:00:00Z", "video": False, "found": ["google"]})
    out = merge_items(items, 0.8)
    assert out.pop()["outlet"] == "z.com"
    assert [o["url"] for o in out] == ["https://other.com/y", "https://paper.com/x-wins?utm_source=a"]
    assert out[1]["found"] == ["gdelt", "google"]
    assert out[1]["outlet"] == "The Paper"
    assert out[1]["date"] == "2026-12-09T09:00:00Z"


def test_parse_google_rss():
    body = b"""<?xml version="1.0"?><rss><channel>
      <item><title>Senator X speaks - The Paper</title><link>https://news.google.com/rss/articles/1</link>
      <pubDate>Wed, 16 Dec 2026 15:00:00 GMT</pubDate><source url="https://paper.com">The Paper</source></item>
    </channel></rss>"""
    [it] = parse_google_rss(body)
    assert it["title"] == "Senator X speaks" and it["outlet"] == "The Paper" and it["domain"] == "paper.com"
    assert it["date"] == "2026-12-16T15:00:00Z" and it["found"] == ["google"]


def test_news_names_and_queries():
    assert news_name({"id": "S1", "first": "Bernard", "nickname": "Bernie", "last": "Sanders", "name": "Bernard Sanders"}, {}) == "Bernie Sanders"
    assert news_name({"id": "x", "name": "Donald J. Trump"}, {}) == "Donald Trump"
    assert news_name({"id": "x", "name": "Robert F. Kennedy, Jr."}, {"x": "RFK Jr."}) == "RFK Jr."
    q = queries_for({"id": "S1", "first": "Bernard", "nickname": "Bernie", "last": "Sanders", "chamber": "senate"}, {})
    assert q["gdelt"].startswith('"Bernie Sanders" Senator') and q["google"].startswith('"Bernie Sanders" (Senator')
    q = queries_for({"id": "ag", "name": "Todd Blanche", "chamber": "executive", "role": "Attorney General"}, {})
    assert '"Attorney General"' in q["gdelt"]
    q = queries_for({"id": "s", "name": "Marco Rubio", "chamber": "executive", "role": "Secretary of State"}, {})
    assert q["google"] == '"Marco Rubio" Secretary'
    assert rotation_group("S000033", 3) == rotation_group("S000033", 3) in (0, 1, 2)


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

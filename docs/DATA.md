# Data files

Every JSON file the site reads lives under `site/public/data/` and is published
at `https://mattridenour56.github.io/politics-dashboard/data/...`.
**Update this file whenever a JSON shape changes** (see CLAUDE.md).

Conventions:
- Person `id` = bioguide ID for members of Congress (e.g. `S000033`); a slug for the
  President and cabinet (e.g. `president`, `secretary-of-state`).
- Dates/times are ISO 8601 in UTC (`2026-12-10T07:17:00Z`).
- Missing data is `null`, never a fake zero.
- No file ever contains an API key; stored URLs have keys stripped.

## `index.json` — one row per person (for search and the directory)

Written by: `members` fetcher (`pipeline/fetchers/members.py`); `money` adds one field. Compact JSON, about
155 KB for ~560 people (keep under ~300 KB). Order: President, Vice President and
cabinet (in `config/executive.yaml` order), then senators, then House, each by state
and district.

```json
{
  "generated": "2026-12-10T07:17:00Z",
  "sample": true,               // present and true only for made-up sample data (none since Phase 2)
  "people": [
    {
      "id": "S000033",
      "name": "Bernard Sanders",
      "role": "Senator",          // "Senator" | "Representative" | "Delegate" | "Resident Commissioner" | cabinet title
      "party": "I",               // "D" | "R" | "I"; null for cabinet officials
      "state": "VT",              // null for executive
      "district": null,           // House only; 0 = at-large
      "chamber": "senate",        // "house" | "senate" | "executive"
      "photo": "https://...jpg",  // unitedstates.github.io photo; null for executive.
                                  // If it fails to load, show /placeholder-person.svg
      "caucuses": ["cpc"],        // caucus ids from config/caucuses.yaml
      "money": { "cycle": 2026, "raised": 27106907, "small": 70.4, "home": 3.1, "pac": 0.0 }
                                  // added weekly by the money step (Congress only; kept by the members
                                  // step). small/pac = % of money given directly to the campaign;
                                  // home = % of itemized individual money. null = no FEC totals;
                                  // field missing = not fetched yet
    }
  ]
}
```

## `meta.json` — pipeline status

Written by: `pipeline/run_all.py` after every run.

```json
{
  "lastRun": "2026-12-10T07:20:41Z",
  "sources": {
    "members": {
      "status": "ok",                 // "ok" | "error"
      "lastAttempt": "2026-12-10T07:17:05Z",
      "lastSuccess": "2026-12-10T07:17:05Z",
      "items": 541,                   // count of records produced, or null
      "warnings": ["..."],            // up to 50 plain-text warnings
      "error": null,                  // error text when status is "error"
      "seconds": 12.4
    }
  }
}
```

## `people/{id}.json` — full detail per person

Written by: `members` fetcher. One file per person in `index.json`; files for people
no longer listed are deleted on each run.

### Members of Congress (`id` = bioguide ID)

Sources: [unitedstates/congress-legislators](https://github.com/unitedstates/congress-legislators)
(`legislators-current`, `-social-media`, `-district-offices`, `committees-current`,
`committee-membership-current`), joined on bioguide ID; caucuses from `config/caucuses.yaml`.

```json
{
  "id": "S000033",
  "generated": "2026-12-10T07:17:00Z",
  "name": "Bernard Sanders",           // official full name
  "first": "Bernard", "last": "Sanders", "nickname": "Bernie",   // nickname may be null
  "role": "Senator",                   // as in index.json
  "chamber": "senate",
  "party": "I", "partyFull": "Independent",
  "caucusWith": "Democrat",            // only for independents; else null
  "state": "VT", "stateName": "Vermont",
  "district": null,                    // House only; 0 = at-large
  "senateClass": 1, "stateRank": "senior",   // Senate only; else null
  "gender": "M", "birthday": "1941-09-08",
  "photo": "https://unitedstates.github.io/images/congress/225x275/S000033.jpg",
  "term": { "start": "2025-01-03", "end": "2031-01-03" },     // current term
  "servingSince": { "congress": "1991-01-03", "thisChamber": "2007-01-04" },
  "leadership": [ { "title": "Speaker of the House", "chamber": "house", "start": "2025-01-03", "end": null } ],
  "contact": {
    "office": "332 Dirksen Senate Office Building",
    "address": "332 Dirksen Senate Office Building Washington DC 20510",
    "phone": "202-224-5141",
    "website": "https://www.sanders.senate.gov",
    "contactForm": "https://www.sanders.senate.gov/contact/",   // null if none listed
    "rss": "http://www.sanders.senate.gov/rss/"                 // null if none listed
  },
  "social": {                          // only accounts that exist; url null if no safe pattern
    "twitter":  { "handle": "SenSanders", "url": "https://x.com/SenSanders" },
    "bluesky":  { "handle": "sanders.senate.gov", "url": "https://bsky.app/profile/sanders.senate.gov" }
    // also facebook, youtube, youtube_id, instagram, threads, mastodon, tiktok, ...
  },
  "districtOffices": [                 // keys present only when known
    { "address": "1 Church St.", "suite": "3rd Floor", "city": "Burlington", "state": "VT",
      "zip": "05401", "phone": "802-862-0697", "fax": "802-860-6370", "latitude": 44.48, "longitude": -73.21 }
  ],
  "committees": [
    {
      "id": "SSHR",                    // thomas_id from committees-current.yaml
      "name": "Senate Committee on Health, Education, Labor, and Pensions",
      "chamber": "senate",             // "house" | "senate" | "joint"
      "url": "https://www.help.senate.gov/",
      "title": "Ranking Member",       // Chair, Ranking Member, Vice Chair, Ex Officio... or null
      "rank": 1,                       // seniority within their side, or null
      "side": "minority",              // "majority" | "minority"
      "subcommittees": [ { "id": "SSHR12", "name": "...", "title": null, "rank": 2, "side": "minority" } ]
    }
  ],
  "caucuses": [ { "id": "cpc", "name": "Congressional Progressive Caucus", "source": "https://..." } ],
  "ids": {                             // cross-reference IDs (null when unknown)
    "bioguide": "S000033", "fec": ["S4VT00033", "H8VT01016"], "govtrack": 400357,
    "opensecrets": "N00000528", "votesmart": 27110, "wikipedia": "Bernie Sanders",
    "ballotpedia": "Bernie Sanders", "wikidata": "Q359442", "lis": "S313", "icpsr": 29147, "cspan": 994
  },
  "links": {                           // ready-made outside links (null when the ID is missing)
    "congressGov": "https://www.congress.gov/member/S000033",
    "bioguide": "https://bioguide.congress.gov/search/bio/S000033",
    "govtrack": "https://www.govtrack.us/congress/members/400357",
    "opensecrets": "https://www.opensecrets.org/members-of-congress/summary?cid=N00000528",
    "wikipedia": "https://en.wikipedia.org/wiki/Bernie_Sanders",
    "fec": ["https://www.fec.gov/data/candidate/S4VT00033/"]
  },
  "sources": {                         // where each part came from, for "source" links
    "roster": "https://github.com/unitedstates/congress-legislators/blob/main/legislators-current.yaml",
    "social": "...legislators-social-media.yaml",
    "districtOffices": "...legislators-district-offices.yaml",
    "committees": "...committee-membership-current.yaml",
    "caucuses": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/caucuses.yaml",
    "photo": "https://unitedstates.github.io/images/congress/225x275/S000033.jpg"
  }
}
```

### Sections added by the `meters` step (members of Congress only)

Written by `pipeline/fetchers/meters.py` from the vote and bill files below. The `members`
step keeps these sections when it rewrites a person file. Each is `null` when its source
file is missing.

```json
{
  "votes": {
    "congress": 119, "chamber": "house",
    "held": 880, "cast": 861, "missed": 19, "present": 3,   // whole Congress so far
    "partyLinePct": 94.1,              // whole Congress; null if no party-split votes
    "note": "Counts cover this whole Congress; the meters use the window set in config/scoring.yaml.",
    "recent": [                        // newest first; how many: config/pipeline.yaml person_files.recent_votes
      { "id": "h119-2-520", "date": "2026-12-10", "question": "On Passage", "description": "...",
        "bill": { "id": "hr1234-119", "label": "H.R. 1234", "url": "https://www.congress.gov/bill/119th-congress/house-bill/1234" },
        "result": "Passed", "position": "Y", "positionText": "Yea / Aye / Guilty",
        "source": "https://clerk.house.gov/evs/2026/roll520.xml" }
    ],
    "source": "data/votes/house-119.json"
  },
  "legislation": {
    "congress": 119, "sponsoredCount": 31, "cosponsoredCount": 412,
    "sponsored": [ { "id": "hr1234-119", "label": "H.R. 1234", "title": "...", "introduced": "2025-03-01",
                     "policyArea": "Health", "stage": "reported", "cosponsors": 12,
                     "cosponsorParties": { "D": 7, "R": 5 }, "latestAction": { "date": "...", "text": "..." },
                     "url": "https://www.congress.gov/bill/119th-congress/house-bill/1234" } ],
    "cosponsored": [ { "id": "s99-119", "label": "S. 99", "title": "...", "introduced": "...",
                       "sponsor": "S000033", "sponsorParty": "I", "stage": "introduced", "url": "..." } ],
    "note": null,                      // text when some cosponsor lists are still partial
    "source": "data/bills/119.json"
  },
  "meters": {
    "attendance":     { "score": 97.8, "band": "good", "explanation": "Voted in 489 of 500 roll calls (97.8%) held in the last 365 days.",
                        "inputs": { "votesHeld": 500, "votesCast": 489, "votesMissed": 11, "...": "..." }, "enoughData": true },
    "partyLine":      { "score": 94.1, "band": "good", "explanation": "...", "inputs": { "...": "..." }, "enoughData": true },
    "effectiveness":  { "score": 25.0, "band": "poor", "explanation": "...", "inputs": { "...": "..." }, "enoughData": true },
    "bipartisanship": { "score": null, "band": null, "explanation": "Fewer than 5 bills to judge; not enough data.",
                        "inputs": { "...": "..." }, "enoughData": false },
    "computed": "2026-12-11T07:40:00Z",
    "config": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/scoring.yaml",
    "configVersion": 1
  }
}
```

Meter rules: every meter is `score` 0-100 (or `null` = not enough data / not applicable),
`band` (`good` / `fair` / `poor` from `bands` in `config/scoring.yaml`), a one-line
`explanation` and the `inputs` used. Party line is a neutral fact, not "good" or "bad", even
though it carries a band. The Speaker's attendance is `null` by default (`exclude_speaker`).

### Section added by the weekly `money` step (members of Congress only)

The `members` step keeps it when it rewrites a person file. `null` until money is first fetched.

```json
{
  "money": {
    "cycle": 2026, "raised": 27106906.85, "contributions": 25600194.57,
    "smallDollarPct": 70.4, "pacPct": 0.0, "homeStatePct": 3.1, "cashOnHand": 19865831.49, "coverageEnd": "2026-11-23",
    "note": "...", "source": "data/money/S000033.json",
    "committee": { "id": "C00411330", "name": "...", "url": "..." }, "fetched": "2026-12-15T03:00:00Z"
  }
  // when fetched but the FEC has no totals: { "cycle": null, "notes": ["why"], "source": null }
}
```

The `meters` section gains `donorSources` (same shape as the other meters; inputs list the cycle,
share base, each share, the weights, floor/ceiling and the raw score). It is computed by the
nightly/weekly `meters` step from `money/{id}.json` using `donor_sources` in `config/scoring.yaml`.

### President, Vice President and cabinet (`id` = slug, e.g. `attorney-general`)

Source: `config/executive.yaml` (hand/Claude-maintained, checked against whitehouse.gov).

```json
{
  "id": "attorney-general",
  "generated": "2026-12-10T07:17:00Z",
  "name": "Todd Blanche",
  "role": "Attorney General",          // exact title from whitehouse.gov
  "chamber": "executive",
  "party": null,                       // set for President and Vice President only
  "state": null, "district": null,
  "photo": null,                       // site shows /placeholder-person.svg
  "department": "Department of Justice",
  "term": { "start": null, "end": null },   // start = date sworn in to this post, null if unknown
  "contact": { "website": "https://www.justice.gov/", "phone": null, "rss": null },
  "federalRegister": {
    "agency": "justice-department",    // federalregister.gov agency slug, or null
    "agencyUrl": "https://www.federalregister.gov/agencies/justice-department",
    "president": null,                 // "donald-trump" on the President's file only
    "presidentUrl": null
  },
  "verify": true,                      // true = something still needs a human/Claude check
  "verifyNote": "start date unknown; ...",
  "notes": ["Office phone numbers for executive officials are not collected yet."],
  "committees": [], "caucuses": [],
  "sources": {
    "roster": "https://www.whitehouse.gov/administration/the-cabinet/",
    "config": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/executive.yaml",
    "checked": "2026-12-10"
  }
}
```

## `groups.json` — parties, caucuses, state delegations, committees

Written by: `members` fetcher. Compact JSON (~110 KB). Member lists are person ids.

```json
{
  "generated": "2026-12-10T07:17:00Z",
  "sources": { "roster": "...", "committees": "...", "caucuses": "..." },
  "parties":  [ { "id": "D", "name": "Democrats", "members": ["A000370", "..."] } ],   // Congress only
  "caucuses": [
    { "id": "cpc", "name": "Congressional Progressive Caucus", "kind": "ideological",  // or "issue"
      "chamber": "house", "lean": "left",              // lean null for issue caucuses
      "source": "https://progressives.house.gov/caucus-members",   // may be null for stubs
      "asOf": "2025-12-01",                            // null if never filled
      "members": ["A000370", "..."] }                   // current members only
  ],
  "states": [ { "id": "VT", "name": "Vermont", "senate": ["S000033", "W000800"], "house": ["B001318"] } ],
  "committees": [
    { "id": "SSHR", "name": "...", "chamber": "senate", "url": "https://...",
      "members": ["..."], "leaders": [ { "id": "C000880", "title": "Chairman" } ],
      "subcommittees": [ { "id": "SSHR12", "name": "...", "members": ["..."], "leaders": [] } ] }
  ],
  "executive": ["president", "vice-president", "secretary-of-state", "..."]
}
```

## `votes/{chamber}-{congress}.json` — every roll call (e.g. `votes/house-119.json`)

Written by: `votes_house` (House Clerk XML, Congress.gov `/house-vote` as fallback) and
`votes_senate` (senate.gov XML; `lis_member_id` mapped to bioguide with congress-legislators).
Incremental: each run adds only roll calls not stored yet. One vote per line so git diffs stay
small. About 0.9 MB for the House and 0.4 MB for the Senate per Congress.

```json
{
  "generated": "2026-12-11T07:30:00Z", "chamber": "house", "congress": 119,
  "sources": { "rollCalls": "https://clerk.house.gov/Votes", "xml": "https://clerk.house.gov/evs/{year}/roll{NNN}.xml", "...": "..." },
  "codes": { "Y": "Yea / Aye / Guilty", "N": "Nay / No / Not Guilty", "P": "Present", "V": "Not Voting",
             "O": "Other answer (e.g. a name in a Speaker election)", ".": "Not a member when this vote was held" },
  "members": [ { "id": "A000370", "name": "Adams", "party": "D", "state": "NC" } ],   // Senate adds "lis"
  "votes": [
    { "id": "h119-2-74", "session": 2, "roll": 74, "date": "2026-02-24", "time": "14:18",   // Eastern time
      "question": "On Agreeing to the Resolution", "type": "RECORDED VOTE",   // Senate: majority needed, e.g. "3/5"
      "result": "Passed", "description": "Providing for consideration of ...",
      "document": "H RES 1075",        // raw document id; Senate nominations look like "PN12-1"
      "bill": { "id": "hres1075-119", "label": "H.Res. 1075", "url": "https://www.congress.gov/..." },   // null if not a bill
      "totals": { "yea": 208, "nay": 187, "present": 0, "notVoting": 37, "other": 0 },
      "byParty": { "R": { "yea": 208, "nay": 0, "present": 0, "notVoting": 10, "other": 0 }, "D": { "...": 0 } },
      "source": "https://clerk.house.gov/evs/2026/roll074.xml",
      "positions": "YYN.V..." }        // one code per entry in "members", same order; missing tail = "."
  ]
}
```

To find how member X voted on vote V: `i = members.findIndex(m => m.id === X)`, then
`V.positions[i]` (or `"."` if the string is shorter).

## `bills/{congress}.json` — every bill and resolution (e.g. `bills/119.json`)

Written by: `bills` (Congress.gov API). One bill per line. About 16 MB; the site should not load
it on the list page (person files carry each member's own list).

```json
{
  "generated": "...", "congress": 119, "sources": { "api": "https://api.congress.gov/", "...": "..." },
  "state": {                            // bookkeeping for incremental runs
    "listUpdatedThrough": "2026-12-11T07:20:00Z",   // next run asks for bills changed since this
    "memberListsFetched": "2026-12-11",
    "detailBacklog": 18000,              // bills not yet fetched in detail
    "lastRunRequests": 3000
  },
  "stages": ["introduced", "committee_action", "reported", "passed_one_chamber", "passed_both", "became_law"],
  "bills": [
    { "id": "hr1234-119", "congress": 119, "type": "HR", "number": 1234, "label": "H.R. 1234",
      "title": "...", "introduced": "2025-03-01", "originChamber": "House", "policyArea": "Health",
      "latestAction": { "date": "2025-04-02", "text": "Referred to the Subcommittee on Health." },
      "updated": "2026-01-15",          // Congress.gov updateDate
      "sponsor": "A000370", "sponsorParty": "D",
      "cosponsors": ["B001318", "..."], // bioguide IDs, withdrawn cosponsors left out
      "cosponsorParties": { "D": 7, "R": 5 },
      "cosponsorCount": 12,
      "cosponsorsFrom": "congress.gov", // or "member-lists": only current members, until fetched in detail; null = none known
      "laws": ["119-21"],               // public law numbers if enacted
      "committeeReports": 1,            // null until fetched in detail
      "floorVotes": ["h119-2-74"],      // ids in votes/*.json about this bill
      "stage": "reported",              // furthest stage (approximate; see pipeline/fetchers/bills.py)
      "detailFetched": "2026-12-11",    // null = never fetched in detail
      "stale": false,                   // true = changed upstream, waiting for a detail refresh
      "url": "https://www.congress.gov/bill/119th-congress/house-bill/1234" }
  ]
}
```

## `major_bills.json` — major legislation

Written by: `major_bills`, using `config/major_bills.yaml` (any rule makes a bill major).

```json
{
  "generated": "...", "congress": 119,
  "rules": { "any_floor_vote": true, "min_cosponsors": 50, "min_news_mentions": 20, "news_window_days": 30, "became_law": true },
  "config": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/major_bills.yaml",
  "counts": { "floor_vote": 400, "cosponsors": 900, "news": 0, "became_law": 157 },
  "notes": ["newsMentions is null until news counts arrive (Phase 6), so no bill is major from news yet."],
  "bills": [                             // newest latest action first
    { "id": "hr2347-119", "label": "H.R. 2347", "title": "...", "url": "...",
      "reasons": ["floor_vote", "became_law"],   // which rules it meets
      "stage": "became_law", "policyArea": "...", "introduced": "...", "latestAction": { "date": "...", "text": "..." },
      "sponsor": "A000375", "sponsorParty": "R", "cosponsorCount": 3, "cosponsorParties": { "D": 1, "R": 2 },
      "floorVotes": [ { "id": "h119-2-301", "chamber": "house", "date": "...", "question": "On Passage",
                        "result": "Passed", "source": "https://clerk.house.gov/evs/2026/roll301.xml" } ],
      "newsMentions": 34,                // news articles in the last news_window_days; null = not counted yet
      "news": { "count": 34, "capped": false, "checked": "2026-12-17", "title": "Laken Riley Act",
                "source": "https://news.google.com/search?q=..." } }   // null when not counted; source = the search behind the count
  ]
}
```

`newsMentions` comes from `news/bills.json` (the `bill_news` step). A count older than
`news_window_days` is treated as null.

## `today.json` — "in DC today"

Written by: `today`, nightly and by `.github/workflows/today.yml` (about noon, 4 PM and 8 PM
Eastern on weekdays), right after the two vote steps. "Today" = calendar date in Washington.

```json
{
  "generated": "2026-12-11T17:05:00Z", "date": "2026-12-11", "timezone": "America/New_York",
  "chambers": {
    "house":  { "inSession": true, "floorActions": 41, "note": "41 floor actions logged.",
                "source": "https://clerk.house.gov/floor/20261211.xml", "votesToday": 3,
                "rollCalls": [ { "id": "h119-2-521", "time": "12:01", "question": "...", "bill": "H.R. 1",
                                 "result": "Passed", "source": "..." } ] },
    "senate": { "inSession": true, "note": "Convene at 10:00 a.m.", "proForma": false,
                "source": "https://www.senate.gov/legislative/floor_activity_pail.htm", "votesToday": 0, "rollCalls": [] }
  },
  "members": { "A000370": true, "S000033": null }   // true voted, false missed all, null = no votes held today
}
```

`inSession` is `null` when the source could not be read.

## `meters.json` — scores for list pages

Written by: `meters`. Compact (~40 KB). Scores only; explanations and inputs are in each
person file's `meters` section.

```json
{
  "generated": "...", "congress": 119, "configVersion": 1,
  "config": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/scoring.yaml",
  "detail": "data/people/{id}.json -> meters (explanation and inputs)",
  "members": { "A000370": { "attendance": 97.8, "partyLine": 94.1, "effectiveness": 25.0, "bipartisanship": null, "donorSources": 61.2 } }
}
```

## `money/{id}.json` — campaign money per member (weekly)

Written by: `money` (`pipeline/fetchers/money.py`), from the [OpenFEC API](https://api.open.fec.gov/developers/),
by the weekly `money` workflow (Sundays) — not the nightly run. One file per member of Congress
(no files for the executive). Loaded by the site only when a member's Money panel is opened.

How it is built (about 12 API requests per member):
- **Candidate ID**: from `ids.fec` in the person file, the one for the member's current chamber
  (`H…` House, `S…` Senate); if several, the one active most recently.
- **Committee**: the candidate's principal campaign committee (designation `P`) for the current cycle
  (or the previous one if none), via `/candidate/{id}/committees/`. All figures are this committee's.
  (Committee totals are used rather than `/candidate/{id}/totals/`, which lags behind by months.)
- **Cycles**: the current two-year cycle (ends in an even year) and the previous one.
- **Totals**: `/committee/{id}/totals/`. **By size**: `/schedules/schedule_a/by_size/`.
  **By state**: `/schedules/schedule_a/by_state/` (itemized individual gifts only).
- **Top employers**: `/schedules/schedule_a/by_employer/` — individual donors grouped by the employer
  they reported (placeholders like "RETIRED" or "SELF-EMPLOYED" removed; list in `config/pipeline.yaml`).
  This is money from employees, not from the company.
- **Top committees giving**: `/schedules/schedule_b/by_recipient_id/` — what other committees (PACs,
  party, joint fundraising, conduits) report paying this campaign. Chosen over Schedule A because it
  is pre-aggregated and complete for monthly/quarterly filers. Each is labelled from `/committees/`.
- **Outside spending**: `/schedules/schedule_e/by_candidate/` (independent expenditures for/against).
  **Leadership PACs**: `/committees/?sponsor_candidate_id=`.

```json
{
  "id": "S000033", "fetched": "2026-12-15T03:00:00Z", "generated": "2026-12-15T03:00:00Z",
  "cycles": [2026, 2024],                 // newest first
  "homeState": "VT",
  "candidate": { "id": "S4VT00033", "url": "https://www.fec.gov/data/candidate/S4VT00033/" },     // null if no FEC ID
  "committee": { "id": "C00411330", "name": "FRIENDS OF BERNIE SANDERS",
                 "url": "https://www.fec.gov/data/committee/C00411330/", "lastFiled": "2026-12-02" },  // null if none
  "byCycle": {
    "2026": {
      "cycle": 2026,
      "totals": {                         // null if the FEC has no totals for this cycle yet; dollars
        "receipts": 27106906.85,          // everything received
        "contributions": 25600194.57,     // given directly: individuals + PACs + party + candidate
        "individualItemized": 7581545.86, "individualUnitemized": 18018621.71,   // unitemized = small gifts under $200
        "pac": 27.0,                      // PACs and other non-party committees
        "party": 0.0, "candidateSelfFunding": 0.0, "candidateContributions": 0.0, "candidateLoans": 0.0,
        "transfersFromAuthorized": 0.0,   // e.g. from joint fundraising committees
        "otherReceipts": 1353766.53, "disbursements": 17981836.02,
        "cashOnHand": 19865831.49, "debts": 0.0,
        "coverageStart": "2025-01-01", "coverageEnd": "2026-11-23", "lastReport": "POST-GENERAL"
      },
      "bySize": [ { "size": 0, "label": "Under $200", "total": 22531286.32, "count": null },   // size = bucket floor
                  { "size": 200, "label": "$200–$499", "total": 907260.68, "count": 3439 } ],    // 0, 200, 500, 1000, 2000
      "byState": { "itemizedTotal": 7500000.0, "homeState": "VT", "home": 232000.0, "outOfState": 7268000.0, "homePct": 3.1,
                   "top": [ { "state": "CA", "total": 1200000.0, "count": 9000, "url": "https://www.fec.gov/data/receipts/individual-contributions/?..." } ],
                   "note": "Itemized individual gifts only ..." },          // null if no data
      "topEmployers":  [ { "name": "GOOGLE", "total": 19973.25, "count": 300, "url": "https://www.fec.gov/data/receipts/individual-contributions/?...&contributor_employer=GOOGLE" } ],
      "topCommittees": [ { "id": "C00401224", "name": "ACTBLUE", "total": 38340.01, "count": 12,
                           "kind": "conduit (passes along individual gifts)",   // PAC | party committee | joint fundraising committee | leadership PAC | super PAC | ...
                           "url": "https://www.fec.gov/data/committee/C00401224/" } ],
      "links": { "committee": "https://www.fec.gov/data/committee/C00411330/?cycle=2026", "raising": "...?tab=raising&cycle=2026" }
    },
    "2024": { "...": "same shape" }
  },
  "outside": {                            // null when the candidate/committee lookup failed
    "leadershipPacs": [ { "id": "C00...", "name": "PROGRESSIVE VOTERS OF AMERICA", "designation": "Leadership PAC", "url": "..." } ],
    "independentExpenditures": {
      "2026": { "support": 0.0, "oppose": 0.0, "topSupport": [ { "id": "C00...", "name": "...", "total": 0.0, "url": "..." } ],
                "topOppose": [], "url": "https://www.fec.gov/data/independent-expenditures/?candidate_id=S4VT00033&cycle=2026&is_notice=false" }
    },
    "note": "Independent expenditures are ..."
  },
  "summary": { "cycle": 2026, "raised": 27106906.85, "contributions": 25600194.57, "smallDollarPct": 70.4,
               "pacPct": 0.0, "homeStatePct": 3.1, "cashOnHand": 19865831.49, "coverageEnd": "2026-11-23", "note": "..." },
               // newest cycle that has totals; null if none
  "notes": ["The FEC lists no principal campaign committee for H0XX00000 in 2026 or 2024."],   // why data is missing
  "sources": { "api": "https://api.open.fec.gov/developers/", "fec": "https://www.fec.gov/data/" }
}
```

Percentages in `summary`: small-dollar % and PAC % are of `contributions` (money given directly to
the campaign); home-state % is of itemized individual money with an address.

## `news/{id}.json` — news links and footage per person (nightly, rotating)

Written by: `news` (`pipeline/fetchers/news.py`, helpers in `newsutil.py`). One file per person in
`index.json`. Search = quoted name + role word, on the [GDELT DOC 2.0 API](https://api.gdeltproject.org/api/v2/doc/doc)
and the Google News RSS search. Each night searches a rotating share of people
(`news.rotation_groups` in `config/pipeline.yaml`) plus everyone on `config/watchlist.yaml`;
stories are kept `keep_days` (30), so the file always holds the last month. Merged and
de-duplicated by URL and near-identical headline.

```json
{
  "id": "S000033", "name": "Bernard Sanders", "generated": "2026-12-17T08:10:00Z",
  "windowDays": 30, "searchDays": 7,
  "query": { "name": "Bernie Sanders", "gdelt": "\"Bernie Sanders\" Senator sourcelang:english",
             "google": "\"Bernie Sanders\" (Senator OR Sen.)" },
  "lastSearched": { "gdelt": "2026-12-17T08:10:00Z", "google": "2026-12-17T08:10:03Z" },  // per source; null = never
  "lastStatus": { "gdelt": "ok", "google": "ok" },        // "ok" | "error" | "skipped: failing tonight"
  "nextSearch": "every 3 nights",                          // or "nightly" (watchlist)
  "sources": { "gdelt": "https://api.gdeltproject.org/api/v2/doc/doc?...&format=html",   // human-readable searches
               "googleNews": "https://news.google.com/search?q=...", "googleRss": "https://news.google.com/rss/search?q=...",
               "config": "https://github.com/.../config/pipeline.yaml" },
  "footage": {
    "cspanPerson": "https://www.c-span.org/person/?994",   // null without a C-SPAN id
    "cspanSearch": "https://www.c-span.org/search/?searchtype=Videos&query=Bernie+Sanders",
    "floorVideo": { "label": "Senate floor video archive", "url": "https://www.senate.gov/floor/" },  // null for executive
    "floorDays": null,                                     // reserved: days they spoke, when a free source exists
    "note": "..."
  },
  "synopsis": "ai/news/S000033.json (written by the Phase 7 Claude task; absent until then)",
  "items": [                                               // newest first, at most max_items_per_person
    { "url": "https://www.example.com/story", "title": "Sanders ...", "outlet": "The Paper",   // outlet null if only the domain is known
      "domain": "example.com", "date": "2026-12-16T15:00:00Z",
      "video": false,                                      // YouTube, C-SPAN, network video pages, "WATCH:" headlines
      "found": ["gdelt", "google"] }                       // which searches returned it
  ]
}
```

Google News links are news.google.com redirect links (they open the story). When the same story
comes from GDELT too, the direct link is kept.

## `news/bills.json` — news mention counts per candidate bill (nightly)

Written by: `bill_news`, before `major_bills`. Candidates: last night's major bills, bills with at
least `news.bill_candidate_min_cosponsors` cosponsors, and bills past "introduced" with action in the
last `news_window_days`. At most `news.bill_max_queries_per_run` searches a night, oldest count first;
each count is redone after `bill_recount_days`. One bill per line.

```json
{
  "generated": "...", "congress": 119, "windowDays": 30, "source": "...", "about": "...",
  "state": { "candidates": 1800, "dueTonight": 1500, "searched": 150, "googleFallbacks": 0, "titleRequests": 150, "minutes": 14.2 },
  "bills": [
    { "id": "hr1-119",
      "searchTitle": "One Big Beautiful Bill Act",   // popular/short title from Congress.gov (null = none; number used)
      "count": 250, "capped": true,                  // capped = at least this many
      "checked": "2026-12-17", "via": "gdelt",       // "gdelt" | "google" (fallback when GDELT refuses)
      "query": "\"One Big Beautiful Bill Act\" sourcelang:english",
      "source": "https://api.gdeltproject.org/api/v2/doc/doc?...&format=html",   // human-readable search
      "error": null }
  ]
}
```

## `executive/{id}.json` — Federal Register actions per executive official (nightly)

Written by: `executive` (`pipeline/fetchers/executive.py`), from the
[Federal Register API](https://www.federalregister.gov/developers/documentation/api/v1) (no key).
`id` = the person id from `config/executive.yaml`. Last `executive.days` (90) days.
President: executive orders, memoranda, proclamations. Departments (agency slug in
`config/executive.yaml`, sub-agencies included): final rules, proposed rules, and notices that are
significant or match `executive.notice_keywords`. Press releases from `press_rss` when set.

```json
{
  "id": "secretary-of-labor", "name": "Keith Sonderling", "title": "Secretary of Labor",
  "department": "Department of Labor", "generated": "...", "since": "2026-09-18", "days": 90,
  "agency": "labor-department", "agencyUrl": "https://www.federalregister.gov/agencies/labor-department",
  "counts": { "final_rule": 13, "proposed_rule": 8, "notice": 2 },
  "routine": 2,                         // how many items are marked routine (see below)
  "searches": [ { "label": "Final and proposed rules", "url": "https://www.federalregister.gov/documents/search?..." } ],
  "notes": ["No press-release feed confirmed for this department yet (...)"],
  "error": null,                        // text when tonight's request failed (the previous items are kept)
  "items": [                            // newest first
    { "id": "2026-25792",               // Federal Register document number (or the link, for press releases)
      "kind": "final_rule",             // executive_order | memorandum | proclamation | final_rule | proposed_rule | notice | press_release
      "kindText": "Final rule", "date": "2026-12-17",   // publication date
      "signed": null,                   // presidential documents: signing date
      "number": null,                   // executive order number
      "title": "...", "action": "Final rule.", "abstract": "... (max 400 chars)",
      "significant": true,              // EO 12866 significant (null = not stated)
      "agencies": ["Labor Department", "Wage and Hour Division"],
      "effective": "2027-01-16", "commentsClose": null,
      "url": "https://www.federalregister.gov/documents/...", "pdf": "https://www.govinfo.gov/...pdf",
      "routine": false,                 // title starts with one of executive.routine_title_prefixes (hidden by default)
      "source": "federal_register" }    // or "press_rss"
  ]
}
```

## `executive/summary.json` — Executive page summary

Written by: `executive`. Per person: `counts`, `total`, `routine`, `searches`, and `latest` (the
newest `executive.summary_items` non-routine items, same shape as above); `stale: true` when tonight's
request failed and the previous file was used. Also `since`, `days`, `source`, and `kinds`
(kind → display text).

## `issues.json` — congressional action per tracked issue (nightly)

Written by: `issues` (`pipeline/fetchers/issues.py`) from `config/issues.yaml`, `bills/{congress}.json`,
the vote files, `major_bills.json` and `news/bills.json` (popular titles). No downloads.

```json
{
  "generated": "...", "congress": 119, "config": "https://github.com/.../config/issues.yaml",
  "about": "...", "polls": "ai/polls.json",
  "stages": ["introduced", "committee_action", "reported", "passed_one_chamber", "passed_both", "became_law"],
  "issues": [
    { "id": "gun-policy", "name": "Gun policy", "description": "...", "keywords": ["gun", "..."], "policyAreas": ["..."],
      "counts": { "bills": 137, "major": 9, "withFloorVote": 4, "floorVotes": 7,
                  "byStage": { "introduced": 110, "committee_action": 12, "reported": 5, "passed_one_chamber": 6, "passed_both": 1, "became_law": 3 } },
      "bills": [                         // at most max_bills_listed: major first, then furthest stage, most cosponsors
        { "id": "hr38-119", "label": "H.R. 38", "title": "...", "popularTitle": "Constitutional Concealed Carry Reciprocity Act",
          "url": "https://www.congress.gov/...", "stage": "reported", "policyArea": "Crime and Law Enforcement",
          "introduced": "2025-01-03", "latestAction": { "date": "...", "text": "..." },
          "sponsor": "H001093", "sponsorParty": "R", "cosponsorCount": 160, "cosponsorParties": { "R": 160 },
          "major": true, "newsMentions": 12,
          "votes": [ { "id": "h119-1-300", "chamber": "house", "date": "...", "question": "On Passage", "result": "Passed",
                       "totals": { "yea": 220, "nay": 200, "present": 0, "notVoting": 12, "other": 0 },
                       "byParty": { "R": { "...": 0 } }, "source": "https://clerk.house.gov/evs/..." } ],   // newest 6
          "voteCount": 2 } ]
    }
  ]
}
```

## `ai/polls.json` — public opinion per issue (monthly, Claude task; not created yet)

Written ONLY by the Phase 7 Claude scheduled task, from free published polls (Pew Research, Gallup,
YouGov, AP-NORC). Until the file exists the Issues page says "awaiting first poll update".
Every number must be copied from the linked source; nothing is estimated.

```json
{
  "generated": "2027-01-05T12:00:00Z",
  "method": "Copied by hand from each pollster's published release; ...",   // shown on the page
  "issues": {                            // keyed by issue id from config/issues.yaml
    "gun-policy": { "summary": "Majorities back universal background checks ...", "updated": "2027-01-05" }   // summary may be null
  },
  "polls": [
    { "id": "pew-2026-08-guns-1",        // unique, stable
      "issue": "gun-policy",             // issue id from config/issues.yaml
      "question": "Do you favor or oppose requiring background checks for private gun sales?",   // exact wording
      "pollster": "Pew Research Center",
      "fieldDates": { "start": "2026-07-01", "end": "2026-07-07" },
      "published": "2026-08-01",         // or null
      "sample": { "size": 5100, "population": "U.S. adults", "marginOfError": 1.6 },   // null where not published
      "results": [ { "answer": "Favor", "pct": 85 }, { "answer": "Oppose", "pct": 14 } ],   // as published
      "url": "https://www.pewresearch.org/...",   // the release the numbers come from
      "related": {                       // what Congress did on the same question
        "bills": ["hr715-119"],          // bill ids as in bills/{congress}.json
        "votes": ["s119-1-12"],          // roll-call ids as in votes/*.json
        "note": "Universal background check bill not brought to a vote." } }
  ]
}
```

## `ai/news/{id}.json` — news synopsis per person (Phase 7, not created yet)

Written by the Phase 7 Claude task from the stories in `news/{id}.json`. Read by the member page's
News panel ("synopsis" slot). Planned shape:
`{ "id": "S000033", "generated": "...", "synopsis": "2–4 plain sentences", "sources": [ { "title": "...", "url": "..." } ] }`.

## Browser settings (not a data file)

The site keeps the user's own choices in `localStorage` under the key
`politics-dashboard:settings` (code: `site/src/store.ts`). **My settings → Export** downloads the
same shape as a file, and **Import** reads it back (older or partial files are filled in with
defaults).

```json
{
  "app": "politics-dashboard", "exported": "2026-12-15T01:00:00Z",   // export file only
  "settings": {
    "version": 1,
    "directory": {                       // last-used directory state, restored on return
      "q": "", "chamber": ["house"], "party": ["R"], "state": "", "caucus": "", "committee": "",
      "inDC": false, "upNext": false, "watchlist": false,
      "sort": { "key": "attendance", "dir": -1 },          // dir 1 = A→Z / low→high
      "columns": ["role", "state", "attendance", "partyLine", "effectiveness", "bipartisanship"]
    },
    "savedViews": [ { "id": "k3j9a2", "name": "House GOP by attendance", "view": { "...": "same as directory" } } ],
    "watchlist": ["S000033"],            // pinned person ids
    "customGroups": [ { "id": "x81b", "name": "My delegation", "members": ["S000033", "W000800"] } ],
    "landing": "#/directory/view/k3j9a2" // page opened on a fresh visit
  }
}
```

The site also reads the `bands` and `dashboard` sections of `config/scoring.yaml` at build time
(group cohesion rules, list lengths, search settings).

## `config/` files the pipeline reads (not published)

- `config/caucuses.yaml` — caucus rosters by bioguide ID, one `source_url` per caucus.
  First imported by `pipeline/tools/import_caucuses.py` from the Congressional Data
  Coalition spreadsheet; maintained by hand/Claude afterwards (not fetched nightly).
- `config/executive.yaml` — President, Vice President and cabinet; `verify: true`
  marks entries with fields not yet confirmed from an official page.
- `config/scoring.yaml` — every meter rule and weight (read by `pipeline/scoring.py`).
- `config/major_bills.yaml` — what counts as major legislation.
- `config/pipeline.yaml` — request budgets and rates (e.g. Congress.gov requests per run), news
  rotation and limits (`news`), Federal Register settings (`executive`).
- `config/watchlist.yaml` — people whose news is searched every night (separate from the
  browser-only ★ watchlist).
- `config/issues.yaml` — tracked issues: keywords and Congress.gov policy areas used to match bills;
  issue ids are shared with `ai/polls.json`.

## Planned (documented as each phase adds them)

| File | Phase |
|------|-------|
| `ai/*` (promises, news synopses, today, issue_map, polls, runlog) | 7 (shapes of `ai/polls.json` and `ai/news/{id}.json` above) |

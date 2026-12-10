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

Written by: `members` fetcher (`pipeline/fetchers/members.py`). Compact JSON, about
125 KB for ~560 people (keep under ~300 KB). Order: President, Vice President and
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
      "caucuses": ["cpc"]         // caucus ids from config/caucuses.yaml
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

## `config/` files the pipeline reads (not published)

- `config/caucuses.yaml` — caucus rosters by bioguide ID, one `source_url` per caucus.
  First imported by `pipeline/tools/import_caucuses.py` from the Congressional Data
  Coalition spreadsheet; maintained by hand/Claude afterwards (not fetched nightly).
- `config/executive.yaml` — President, Vice President and cabinet; `verify: true`
  marks entries with fields not yet confirmed from an official page.

## Planned (documented as each phase adds them)

| File | Phase |
|------|-------|
| `votes/{chamber}-{congress}.json`, `today.json`, `bills/{congress}.json`, `major_bills.json` | 3 |
| `money/{id}.json` | 4 |
| `news/{id}.json`, `executive/{slug}.json` | 6 |
| `ai/*` (promises, news synopses, today, issue_map, polls, runlog) | 7 |

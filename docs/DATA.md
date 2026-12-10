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

Written by: Phase 1 sample (by hand); Phase 2 `members` fetcher. Keep under ~300 KB.

```json
{
  "generated": "2026-12-10T07:17:00Z",
  "sample": true,               // present and true only for made-up sample data
  "people": [
    {
      "id": "S000033",
      "name": "Bernard Sanders",
      "role": "Senator",          // "Senator" | "Representative" | "Delegate" | "Resident Commissioner" | cabinet title
      "party": "I",               // "D" | "R" | "I"
      "state": "VT",              // null for executive
      "district": null,           // House only; 0 = at-large
      "chamber": "senate",        // "house" | "senate" | "executive"
      "photo": "https://...jpg",  // or null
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

Arrives in Phase 2. (Empty folder for now.)

## Planned (documented as each phase adds them)

| File | Phase |
|------|-------|
| `groups.json` | 2 |
| `votes/{chamber}-{congress}.json`, `today.json`, `bills/{congress}.json`, `major_bills.json` | 3 |
| `money/{id}.json` | 4 |
| `news/{id}.json`, `executive/{slug}.json` | 6 |
| `ai/*` (promises, news synopses, today, issue_map, polls, runlog) | 7 |

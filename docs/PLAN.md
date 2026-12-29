# Politics Dashboard — Project Plan

A free, self-updating politics dashboard. Live site:
https://mattridenour56.github.io/politics-dashboard/

## Brief

**Who it tracks.** Every current U.S. House member (plus non-voting delegates),
every Senator, the President, the Vice President and the cabinet.

**Hosting is free.** This public GitHub repo + a GitHub Pages static site.
No servers, no databases, no paid services.

**Where data comes from.**
- *Plain data* (rosters, votes, bills, money, news links, Federal Register
  documents) is fetched nightly by GitHub Actions into JSON files under
  `site/public/data/`.
- *Writing that needs judgment* (campaign promises, monthly promise progress,
  news synopses, issue groupings, poll summaries) is done by a Claude Code
  cloud scheduled task on the owner's Claude subscription. It commits JSON under
  `site/public/data/ai/`. **Never call the paid Anthropic API.**

**Per member, the dashboard shows:**
- Photo, party, state/district, committees, caucuses.
- Contact info: DC office phone, website, contact form, social accounts.
- "In DC today": is the chamber in session, and did they vote today.
- Voting record; bills sponsored and cosponsored.
- Campaign promises with a **monthly** progress update (meetings, bills proposed
  or cosponsored, other effective work toward each promise).
- Donations and donors.
- Issue allies (e.g. gun rights, Medicare for All) derived from shared votes,
  cosponsorships and caucus membership.
- Recent news synopsis with links to stories and footage.

**Major legislation** = bills that got a floor vote, OR have many cosponsors,
OR heavy news coverage. Thresholds live in `config/major_bills.yaml`.

**Public opinion.** Free poll sources (Pew Research, Gallup, YouGov, AP-NORC)
compared with what Congress is actually doing on the same issue.

**President and cabinet.** No votes; show policy decisions (executive orders,
rules), reports and news.

**Meters** (visual gauges, 0–100):
attendance, party-line voting, donor sources, promise adherence, legislative
effectiveness (bills advanced past committee), bipartisanship (share of
cosponsors from the other party), and responsiveness to home-state opinion
where data allows. Meters are judgments; **all scoring rules and weights live
in one editable file, `config/scoring.yaml`**, with comments explaining each
knob. The donor meter favors small-dollar and home-state money and penalizes
PAC and out-of-state money.

**Group views:** party, caucus, state delegation, committee and custom subgroups.

**UI:** desktop-first, clean and minimal; dropdowns and expandable panels to dig
deeper and reach source links. Global search + filters/toggles to find anyone.
Customizable views and saved selections stored in the browser (localStorage).
No logins. **Every number on screen links to its source.**

**Audience:** personal use first, public later.

## Tech choices

- **Front end:** Vite + Preact + TypeScript in `site/`, plain CSS (no UI
  framework), hand-made SVG meters. Hash-based routing (`#/member/A000001`) so
  GitHub Pages deep links work.
- **Data pipeline:** Python 3.12 scripts in `pipeline/` (with
  `requirements.txt`), run by GitHub Actions. Each fetcher writes its own JSON
  file(s), so a failure in one does not break the others. Polite rate limiting
  and retries; raw downloads cached in `.cache/` (gitignored).
- **Secrets:** API keys come from environment variables `CONGRESS_API_KEY` and
  `FEC_API_KEY` (GitHub secrets). Never hard-code or print them.
- **Data layout** (full shapes in `docs/DATA.md`):
  - `site/public/data/index.json` — one small row per person, for search. Keep under ~300 KB.
  - `site/public/data/people/{id}.json` — detail per person (id = bioguide ID; cabinet uses a slug).
  - Topic files: `votes/`, `bills/`, `groups.json`, `money/`, `news/`, `executive/`, `today.json`, `major_bills.json`.
  - `site/public/data/meta.json` — last-updated time and warnings per source.
  - `site/public/data/ai/` — written only by Claude scheduled tasks.

## Phases

One Claude Code session per phase, in order. Each phase ends with a pull request.

| # | Phase | What it delivers |
|---|-------|------------------|
| 1 | Foundation | This plan, CLAUDE.md, scoring config, empty site live on GitHub Pages, pipeline skeleton, deploy + nightly workflows |
| 2 | People | Real roster (~540): contacts, committees, caucuses, President and cabinet |
| 3 | Votes and bills | House/Senate roll calls, attendance, party-line, "in DC today", bills, major bills, first meters + tests |
| 4 | Money | FEC totals, size buckets, home-state share, top donors, donor meter, weekly money workflow |
| 5 | Dashboard UI | Search, directory, member pages, meters with "why", group views, compare, saved views |
| 6 | News, polls, cabinet | News links, bill news counts, footage links, Federal Register actions, poll/issue structure |
| 7 | Claude scheduled tasks | Playbooks for promises, news synopses, monthly issues/polls; allies math; validators; UI |
| 8 | Polish and public | Status page, data-quality guards, methodology page, fairness report, Lighthouse, go-public checklist |

## Status

- [x] Phase 1 — Foundation
- [x] Phase 2 — People
- [x] Phase 3 — Votes and bills
- [x] Phase 4 — Money
- [x] Phase 5 — Dashboard UI
- [x] Phase 6 — News, polls, cabinet
- [x] Phase 7 — Claude scheduled tasks (Part A: playbooks, validators, allies math, UI; Part B: owner creates the three scheduled tasks)
- [x] Phase 8 — Polish and public (owner's list before sharing: `docs/GO_PUBLIC.md`)

## Known limits and assumptions

- GitHub pauses scheduled workflows after 60 days with no repo activity; the
  nightly data commits keep the repo active.
- Senate "in session" has no clean feed; we use "any roll call today" plus the
  Senate floor activity page.
- No free poll API remains (FiveThirtyEight closed in 2025), so poll results are
  recorded monthly by the Claude task from Pew, Gallup, YouGov and AP-NORC.
- FEC API limits vary by key (ours reports 60 per minute; basic keys allow about 1,000 per hour).
  The weekly money workflow paces itself from the API's own rate headers and resumes where it
  stopped. Pacing is set in `config/pipeline.yaml` (`fec_api`).
- The House Clerk no longer publishes a per-year roll-call index page
  (`evs/{year}/index.asp` is gone), so the House fetcher walks roll numbers forward
  until the Clerk answers "not found".
- Congress.gov allows 5,000 requests/hour. The 119th Congress has 20,000+ bills, so the
  first bills run seeds everything from members' own lists (~1,900 requests) and the
  nightly run then fetches about 1,500 bills in full detail each night (budget in
  `config/pipeline.yaml`). Until a bill is fetched in detail, its cosponsor list counts
  only current members.
- A bill's `stage` is judged from its latest action text, public law number, committee
  reports and our roll calls, not its full action history (that would cost one more
  request per bill). Good enough for the effectiveness meter; may be refined later.
- News: links and bill counts come from GDELT's downloadable 15-minute files, not its search API (which refuses
  GitHub's machines with HTTP 429) and not Google News (its feed is for personal use only). GDELT allows any use
  with a citation and a link, so **keep the GDELT link on every page that shows this data**.
- GDELT misses some stories, and its name matching can pick up a namesake. Many bill names (abbreviations, small
  words, numbers) can't be counted at all; those are `null`, so such a bill can't become "major" from news alone.
- Footage: there is no free machine-readable list of the days a member spoke on the floor, so the
  member page links to C-SPAN (person page and video search) and the chamber's floor video archive.
- Federal Register "routine" documents (single-aircraft airworthiness directives, safety zones, one
  state's air plan, ...) are kept but hidden by default; the title list is in `config/pipeline.yaml`.
- Issue matching is by title words + Congress.gov policy area (`config/issues.yaml`), so a few
  off-topic bills can slip in; the monthly Claude task decides which of them really belong (ai/issue_map.json).
- Claude scheduled tasks (Phase 7) run on the owner's Claude subscription and share its usage
  allowance. The promise review is spread over a 108-day cycle (~5 members a day), so most members are
  updated about every 3.5 months and leadership about every 30 days. To go faster, remake the rotation
  with fewer days (`python pipeline/tools/make_promise_rotation.py --days 54`) and raise
  `ai.promises.max_people_per_run` in `config/pipeline.yaml`.
- Promise rotation runs as a scheduled task on the owner's Mac, not in the cloud, because the Wayback
  Machine refuses cloud machines. It only runs while the Mac is awake with the Claude app open.
- Campaign promises come from archived campaign sites (Wayback Machine). Sites that were never
  archived, or that make no specific promises, are recorded as such (no promises, no score).
- Issue alignment needs the issue map: an issue with few mapped votes gives few members a score.
  "Pro" is a direction label per issue (`pro_means` in config/issues.yaml), not a judgment.
- The President and cabinet are not reviewed for campaign promises (no votes to check against).
- **A new Congress starts on January 3 of every odd year** (the 120th in 2027). The pipeline and the site work out the
  number from the date, so nothing has to be edited that day. What to expect:
  - Votes and bills start empty. Attendance, party line and allies look back over their usual number of days, so they
    carry on; effectiveness uses the old Congress for 180 days (`config/scoring.yaml`). The old votes and bills stay.
  - The public roster (unitedstates/congress-legislators) is kept by volunteers and may be some days late. The site says
    so at the top of each page until it is updated. Committee seats can be empty for weeks.
  - Caucus lists (`config/caucuses.yaml`) are checked by hand; until then new members are missing and the page says so.
  - Once the roster has the new members, run `python pipeline/tools/make_promise_rotation.py`. Everyone keeps their day and
    new members fill the shortest days. Until then `ai_plan.py` gives each new member a day by itself.
  - senate.gov answers a request for a session with no votes yet with the *previous* session's list, and a request
    for a missing vote with a web page, both as "200 OK". `votes_senate.py` checks the Congress and session of every answer.
- Data-quality guards (`config/guards.yaml`) compare each run with the one before it. A slow decline of a few
  percent a night is not caught; `min` in each check is the floor.
- The news guard proves that a summary names at least two different article pages and claims to have read them. It
  cannot prove they were read. Spot checks of the task's run log do that.
- Fairness report: groups under `fairness.min_group` (10) are marked too small to compare. It describes gaps and
  never changes a score. Close calls are listed by hand in `config/judgment_calls.yaml`.
- The Senate has no clean "in session" feed: `today.json` uses "any roll call today" or
  "today's date is on the Senate floor activity page" (which also lists scheduled sessions).

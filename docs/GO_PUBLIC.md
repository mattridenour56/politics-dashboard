# Before you share the site

The site and its code are already public: anyone with the link can open them. This list is about
what to settle before you hand that link out widely. Checked on December 25, 2026. It is a
practical list, not legal advice.

## Decide these first

### 1. The news links no longer come from Google News

Google's news feed is for personal use only, so the site stopped using it. Story links and bill news counts
now come from [The GDELT Project](https://www.gdeltproject.org/), which allows any use as long as the site names it
and links to it. The member pages and "How it works" do. Please keep those links.

- [ ] Once, right after this change is merged: open the
      [nightly job](https://github.com/mattridenour56/politics-dashboard/actions/workflows/nightly.yml), click
      **Run workflow**, then the green **Run workflow** button. Old Google links are already hidden, so the news lists
      stay empty until this run finishes.
- [ ] Afterwards, open two or three members and check that their News section has stories.

### 2. How people reach you about mistakes

"Report a mistake" on the site opens a GitHub issue. That is free and keeps your email private, but
the sender needs a GitHub account and the report is public. If you want to hear from people without
GitHub accounts, make a separate free email address for the site and ask Claude to add it. Don't use
your personal one.

Decide too how fast you will answer. Fixing a factual mistake about a real person within a few days is a
fair goal.

### 3. Your personal email is visible in the code history

Some of the saved changes on GitHub carry your personal email address, and anyone can look it up. To
stop it for future changes:

1. Open <https://github.com/settings/emails>.
2. Turn on **Keep my email addresses private**.
3. Turn on **Block command line pushes that expose my email**, but only after asking Claude to
   switch this computer to the private address. Otherwise the daily promise task can't save its work.

Removing it from past changes means rewriting the project's history. That is possible but can break
things, and copies may already exist. Leaving the past alone is reasonable.

### 4. Whether others may reuse your code

There is no license, so by default nobody else may copy or build on the code. If you are happy for
others to use it, ask Claude to add the MIT license. If not, do nothing.

## Read these yourself

- [ ] The [fairness report](https://mattridenour56.github.io/politics-dashboard/#/fairness). People will
      ask about it first. Look closely at "Close calls", mainly John Joyce on Medicare and Tom Cotton's two
      "no visible action" entries. If you disagree with one, tell Claude. It adds a new review and keeps
      the old one visible.
- [ ] [How it works](https://mattridenour56.github.io/politics-dashboard/#/methods). It says that Claude
      writes the summaries and promise reviews, and that nobody checks each one first. Make sure you are
      comfortable with that.
- [ ] The [status page](https://mattridenour56.github.io/politics-dashboard/#/status). Share the link on
      a day when nothing needs attention.
- [ ] Two or three members you know well, on your phone.

## Good timing

A new Congress starts on January 3, 2027. The site moves to it by itself, but in the first weeks there are few votes
and bills, and the public lists of new members and committees can be late. Late January or February is a better
time to share it.

## Already taken care of

- **Not a government site:** every page says it is independent and not endorsed by the U.S. government, any
  campaign or any party.
- **Privacy:** no accounts, ads, cookies or visitor tracking. Watchlists and settings stay in the visitor's
  browser. GitHub hosts the site and logs visitors' internet addresses for security, which the site says.
- **Photos:** member photos come from the
  [unitedstates/images](https://github.com/unitedstates/images) project, which says they are public domain.
- **Government data:** votes, bills and Federal Register documents are public records.
- **News text:** the site shows headlines, links and short summaries in its own words, not articles.
- **Campaign money:** federal law bars using individual donors' names and addresses from FEC reports to ask for
  money or for any commercial purpose. The site shows totals, not individual donors. If you ever
  want to charge money or run ads, look at this again first.
- **Bad data:** if a source fails or suddenly shrinks, the last good data stays up and the status page says so.
  A news summary not backed by at least two articles that were read is kept off the site.
- **Cost:** visitors don't use up your Claude plan. GitHub hosts the site free, with a guideline of about
  100 GB of traffic a month.

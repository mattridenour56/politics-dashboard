import { GUARDS, ISSUES_URL, REPO, SCORING, SCORING_URL } from '../config';
import { AboutNav } from '../components/AboutNav';
import { StatusChip } from '../components/PromisesPanel';

const pct = (x: number) => `${Math.round(x * 100)}%`;
const pts = (x: number) => `${+(x * 100).toFixed(0)} points`;
const R = SCORING.rules;

const SECTIONS = [
  ['meters', 'Meters'], ['promises', 'Campaign promises'], ['news', 'News summaries'], ['issues', 'Issues and allies'],
  ['polls', 'Polls'], ['sources', 'Sources'], ['corrections', 'Corrections'],
] as const;

/** Section links scroll instead of changing the address, because the address holds the page (#/methods). */
const jump = (id: string) => {
  const el = document.getElementById(`m-${id}`);
  el?.scrollIntoView();
  el?.focus({ preventScroll: true });
};

/** How everything on the site is made. Every number in the text is read from config/scoring.yaml at build time. */
export function Methods() {
  const { attendance: at, party_line: pl, effectiveness: ef, bipartisanship: bi, donor_sources: ds, promise_adherence: pr, allies: al } = R;
  return (
    <article class="doc">
      <AboutNav page="methods" />
      <h1>How it works</h1>
      <p class="lead">
        This site collects public records about Congress, the President and the cabinet every night and turns some of them into scores.
        The records are facts. The scores are judgments, made by fixed rules that treat every party the same way.
      </p>
      <p>
        <strong>Claude, an AI model made by Anthropic, writes parts of this site:</strong> the news summaries, “Today in Congress”, the campaign promise
        reviews, and the sorting of bills and votes into issues. No person checks each one before it appears. AI can misread
        a source, so every claim links to where it came from, and those parts are labeled wherever they appear.
      </p>
      <ul class="toc" aria-label="On this page">
        {SECTIONS.map(([id, label]) => <li key={id}><button type="button" class="link" onClick={() => jump(id)}>{label}</button></li>)}
      </ul>

      <H id="meters">Meters</H>
      <p>
        Each meter runs from 0 to 100. From {SCORING.bands.good} up is shown as high, {SCORING.bands.fair} to {SCORING.bands.good - 1} as middle, and below that as low.
        When there is too little to go on, the meter says “not enough data” instead of guessing. Click any meter on a member's page to see the numbers behind it.
      </p>
      <dl class="defs">
        <dt>Attendance</dt>
        <dd>
          The share of roll-call votes the member cast in the last {at.window_days} days. Voting “present” counts as showing up. It needs at least {at.min_votes_held} votes.
          <Limit>Absences for illness or family count as missed, because the official records don't give the reason. The Speaker, who by custom rarely votes, gets no score.</Limit>
        </dd>
        <dt>Party-line voting</dt>
        <dd>
          How often the member voted with most of their party, counting only votes where most Democrats and most Republicans were on opposite sides, over the last {pl.window_days} days.
          Independents are compared with the party they caucus with.
          <Limit>This is a plain fact. A high or low number is neither good nor bad.</Limit>
        </dd>
        <dt>Legislative effectiveness</dt>
        <dd>
          How far the member's own bills got. A bill earns {ef.stage_points.committee_action} point for committee action, {ef.stage_points.reported} for leaving committee,
          {' '}{ef.stage_points.passed_one_chamber} for passing one chamber, {ef.stage_points.passed_both} for passing both and {ef.stage_points.became_law} for becoming law.
          An average of {ef.full_score_points_per_bill} points a bill scores 100. Naming a post office and similar bills count for {pct(ef.commemorative_weight)}.
          <Limit>The party in control decides which bills move, so its members score higher. Work folded into someone else's bill is not counted.</Limit>
        </dd>
        <dt>Bipartisanship</dt>
        <dd>
          Half is the share of cosponsors on the member's bills who come from the other party. The other half is the share of bills they cosponsor that were introduced by the other party.
          An even split ({pct(bi.target_share)}) scores 100.
          <Limit>Until the nightly run has read a bill in full, its cosponsor list covers current members only.</Limit>
        </dd>
        <dt>Donor sources</dt>
        <dd>
          Based on money given straight to the member's main campaign committee. Gifts under $200 (weight {pct(ds.rewards.small_dollar_share)}) and larger gifts from the home state ({pct(ds.rewards.home_state_share)}) raise the score.
          Money from PACs and other committees ({pct(ds.penalties.pac_share)}) and larger gifts from other states ({pct(ds.penalties.out_of_state_share)}) lowers it.
          <Limit>Preferring small and local money is a value judgment. Money moved in from joint fundraising committees is left out, because the FEC totals don't say who first gave it.</Limit>
        </dd>
        <dt>Promise adherence</dt>
        <dd>
          The average of the points each promise earns for its latest status, listed in the next section. It needs at least {pr.min_promises} promises.
        </dd>
      </dl>
      <p>
        <strong>When a new Congress begins</strong> (January 3 of odd years), bills start from zero. For the first {ef.previous_congress_days} days, effectiveness is scored on the member's bills from the Congress before, and the meter says so.
        Promises from the campaign a member has just won are not counted as “no visible action” for the first {pr.new_term_grace_days} days. New members show “not enough data” until they have a record.
      </p>
      <p class="small">Every rule and weight is in <a href={SCORING_URL} target="_blank" rel="noopener">config/scoring.yaml</a>.</p>

      <H id="promises">Campaign promises</H>
      <p>
        Claude reviews a few members of Congress a day, so a full round takes three to four months. For each member it:
      </p>
      <ol>
        <li>finds the campaign site for their latest election, as saved by the Wayback Machine before voting day;</li>
        <li>picks up to {SCORING.promises.maxPerCampaign} promises specific enough to check, and copies the exact words (promises from earlier campaigns stay, up to {SCORING.promises.maxPerPerson} in all);</li>
        <li>looks for matching bills, votes, press releases and hearings since the term began;</li>
        <li>gives each promise a status, with links to the evidence.</li>
      </ol>
      <div class="table-wrap" tabIndex={0} role="region" aria-label="What each promise status means">
        <table class="stack-table">
          <thead><tr><th>Status</th><th>What it means</th><th>Earns</th></tr></thead>
          <tbody>
            {Object.keys(pr.status_points).map((s) => (
              <tr key={s}><td><StatusChip status={s} /></td><td class="small">{SCORING.promises.definitions[s]}</td><td data-label="Earns" class="nowrap">{pts(pr.status_points[s])}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        A promise with no visible action that is more than {pr.stale_after_months} months old earns {pts(pr.stale_points)} instead. Past entries are never edited: a new review adds
        a new entry, so the whole history stays visible.
      </p>
      <Limit>
        “No visible action” means this review found nothing. It does not prove that nothing happened: some press pages can't be searched, and the site's own
        vote and bill records start in 2025, so earlier years of a Senate term are checked less thoroughly. A member who made no specific promises gets no score, which is common.
        Statuses involve judgment; the closest calls are listed in the <a href="#/fairness">fairness report</a>.
      </Limit>

      <H id="news">News summaries</H>
      <p>
        News links are collected automatically each night from <a href="https://www.gdeltproject.org/" target="_blank" rel="noopener">The GDELT Project</a>, which reads news sites worldwide and lists the names in each story. A story is linked when it has a person's name and their kind of job title, such as “senator”, so a few links may be about someone else, and some stories are missed. Once a day Claude opens articles about a few people and writes two to four neutral sentences from what it read.
        A summary needs at least {GUARDS.news.min_articles_read} articles that were opened and read, and it links to each of them. One that falls short is kept off the site automatically.
      </p>
      <p>“Today in Congress” is written the same way from official floor records and roll calls.</p>
      <Limit>
        Some outlets block automated reading, so summaries lean toward those that don't, and not everyone has one yet. The President, cabinet and congressional leaders come first.
        A name search can also pick up stories about someone else with the same name.
      </Limit>

      <H id="issues">Issues and allies</H>
      <p>
        Bills are matched to issues by words in their titles and their Congress.gov subject. Each month Claude goes through the matches and marks which bills, votes and caucuses really belong, and which
        direction each one points. “Pro” is only a label for a direction, set out in <a href={ISSUES_URL} target="_blank" rel="noopener">config/issues.yaml</a>.
      </p>
      <p>
        A member's position on an issue combines their votes ({pct(al.alignment.weights.votes)}), the bills they backed ({pct(al.alignment.weights.cosponsorships)}) and their caucuses ({pct(al.alignment.weights.caucuses)}).
        Allies are the members who most often did the same.
      </p>
      <Limit>Matching by words can include a few off-topic bills. An issue with few votes gives few members a position.</Limit>

      <H id="polls">Polls</H>
      <p>
        On the 1st of each month Claude copies results from polls published by Pew Research Center, Gallup, YouGov and AP-NORC, with the exact question, dates, sample size and a link.
        The first update is due on January 1, 2027. Until then the poll sections are empty.
      </p>
      <Limit>
        These are national polls, so they don't show what one state or district thinks. Results depend on wording, and polls from different companies are not averaged together.
      </Limit>

      <H id="sources">Sources</H>
      <ul>
        <li><strong>Members, committees and photos:</strong> the public <a href="https://github.com/unitedstates/congress-legislators" target="_blank" rel="noopener">congress-legislators</a> project</li>
        <li><strong>Votes:</strong> the <a href="https://clerk.house.gov/Votes" target="_blank" rel="noopener">House Clerk</a> and the <a href="https://www.senate.gov/legislative/votes_new.htm" target="_blank" rel="noopener">Senate</a></li>
        <li><strong>Bills:</strong> <a href="https://www.congress.gov/" target="_blank" rel="noopener">Congress.gov</a></li>
        <li><strong>Money:</strong> the <a href="https://www.fec.gov/data/" target="_blank" rel="noopener">Federal Election Commission</a>, updated weekly</li>
        <li><strong>Executive orders and rules:</strong> the <a href="https://www.federalregister.gov/" target="_blank" rel="noopener">Federal Register</a></li>
        <li><strong>News links and bill news counts:</strong> <a href="https://www.gdeltproject.org/" target="_blank" rel="noopener">The GDELT Project</a>. Many bills have names it can't recognize, such as ones with abbreviations. Those are marked “not counted”, not zero</li>
        <li><strong>Old campaign sites:</strong> the <a href="https://web.archive.org/" target="_blank" rel="noopener">Wayback Machine</a></li>
      </ul>
      <p>The <a href="#/status">status page</a> shows when each one last updated. All the code and data are <a href={REPO} target="_blank" rel="noopener">public</a>.</p>

      <H id="corrections">Corrections</H>
      <p>
        Found a mistake? <a href={`${REPO}/issues/new`} target="_blank" rel="noopener">Report it on GitHub</a> (needs a free account) with the page and a link that shows the right information.
        A corrected promise review is added as a new entry, and the old one stays visible.
      </p>
      <p>
        This is an independent project. It is not affiliated with or endorsed by the U.S. government, any campaign or any party. The site has no accounts, ads or visitor tracking of its own.
        Your watchlist and settings stay in your browser. It is hosted by GitHub, and member photos load from GitHub too, so GitHub can see visitors' internet addresses.
      </p>
    </article>
  );
}

function H({ id, children }: { id: string; children: string }) {
  return <h2 id={`m-${id}`} tabIndex={-1}>{children}</h2>;
}

function Limit({ children }: { children: preact.ComponentChildren }) {
  return <p class="limit small"><strong>Limits:</strong> {children}</p>;
}

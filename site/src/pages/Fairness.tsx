import { useState } from 'preact/hooks';
import { SCORING, SCORING_URL } from '../config';
import { useCore } from '../context';
import { dataUrl, useFairness } from '../data';
import { AboutNav } from '../components/AboutNav';
import { PartyTag } from '../components/bits';
import { StatusChip } from '../components/PromisesPanel';
import { fmtDate, ordinal, PARTY_PLURAL } from '../format';
import { METERS } from '../meters';
import { memberHref } from '../router';
import type { FairCall, FairGroup, FairnessFile, MeterKey } from '../types';

type Scope = 'all' | 'house' | 'senate';
const SCOPES: [Scope, string][] = [['all', 'All of Congress'], ['house', 'House'], ['senate', 'Senate']];
const partyName = (p: string) => PARTY_PLURAL[p] ?? 'No party';

/** What could explain a gap, other than bias. Kept next to the numbers so a gap is not read as a verdict. */
const CONTEXT: Partial<Record<MeterKey, string>> = {
  attendance: 'Same rule for everyone. Illness and family leave count as missed votes.',
  partyLine: 'A plain fact, neither good nor bad.',
  bipartisanship: 'Each half also depends on the other party: a score rises when members of the other party sign on to the bill, which the member does not control.',
  donorSources: 'The rule prefers small and home-state money. Whichever party raises more that way scores higher, so this is a value judgment built into the meter.',
  promiseAdherence: 'Promises that needed a new law are easier to keep for the party in control.',
};

/** Who controlled the chambers in the Congress whose bills are scored (worked out from the roster and roll calls). */
function controlText(d: FairnessFile, congress: number | undefined): string {
  const rule = 'The party in control decides which bills move';
  const c = d.control?.find((x) => x.congress === congress) ?? (congress == null ? d.control?.[0] : undefined);
  if (!c?.house || !c.senate) return `${rule}, so a gap in its favor is expected.`;
  const when = `in the ${ordinal(c.congress)} Congress, whose bills are scored here`;
  return c.house === c.senate
    ? `${rule}. ${partyName(c.house)} hold the most seats in both chambers ${when}, so a gap in their favor is expected.`
    : `${rule}. ${partyName(c.house)} hold the most seats in the House and ${partyName(c.senate)} in the Senate ${when}, so each is expected to do better in its own chamber.`;
}

export function Fairness() {
  const { meters } = useCore();
  const f = useFairness();
  const [scope, setScope] = useState<Scope>('all');
  if (f.state === 'loading') return <p class="muted">Loading…</p>;
  if (f.state === 'error') return <><AboutNav page="fairness" /><h1>Fairness report</h1><p class="note">The report is not available ({f.message}).</p></>;
  const d = f.data;
  const all = d.groups.filter((g) => g.chamber === 'all');
  const members = all.reduce((n, g) => n + g.members, 0);
  const reviewed = all.reduce((n, g) => n + g.promises.reviewed, 0);
  const promises = all.reduce((n, g) => n + g.promises.promises, 0);
  const groups = d.groups.filter((g) => g.chamber === scope);

  return (
    <article class="doc wide">
      <AboutNav page="fairness" />
      <h1>Fairness report</h1>
      <p class="lead">
        The same rules apply to every party. They still give different results, and this page shows where. The rules are not adjusted to make the parties come out even.
      </p>
      {reviewed < members / 4 && <p class="banner banner-warn">
        <strong>Promise reviews are just starting: {reviewed} of {members} members so far</strong> ({all.filter((g) => g.promises.reviewed > 0).map((g) => `${g.promises.reviewed} ${partyName(g.party)}`).join(', ')}).
        That is far too few to say how either party keeps its promises.
      </p>}

      <fieldset class="seg scope"><legend class="sr">Chamber</legend>
        {SCOPES.map(([id, label]) => <button type="button" key={id} aria-pressed={scope === id} onClick={() => setScope(id)}>{label}</button>)}
      </fieldset>

      <h2>Scores</h2>
      <p class="muted">
        The large number is the middle member's score. The bar covers the middle half of the group. “Too few” means fewer than {d.minGroup} members have a score, so one or two people could change the result.
      </p>
      {METERS.map((m) => (
        <section class="fair-meter" key={m.key}>
          <h3>{m.label}</h3>
          {groups.map((g) => <ScoreRow key={g.id} g={g} k={m.key} />)}
          {m.key === 'effectiveness' ? <p class="muted small">{controlText(d, meters?.effectivenessCongress)}</p>
            : CONTEXT[m.key] && <p class="muted small">{CONTEXT[m.key]}</p>}
        </section>
      ))}

      <h2>Promise statuses</h2>
      <p class="muted">{promises} promises from {reviewed} members, both chambers. Members are reviewed in a set rotation with leaders first, so those done so far are not a random sample.</p>
      <PromiseTable groups={all} />

      <h2>Who has been covered</h2>
      <CoverageTable groups={groups} />
      <p class="muted small">Leaders come first for news summaries. Senators get more news stories than House members, in both parties.</p>

      <h2>Close calls</h2>
      <p class="muted">
        Reviews where a fair reader could reasonably decide differently, or where the search was incomplete. Listing one here does not change the member's score.
      </p>
      {d.calls.map((c, i) => <Call key={i} c={c} />)}

      <h2>Every promise marked “moved against” or “broken”</h2>
      {d.flagged.length === 0 ? <p class="muted">None so far.</p> : (
        <ul class="plain">
          {d.flagged.map((x) => (
            <li key={x.id} class="flagged">
              <PartyTag party={x.party} /> <a href={memberHref(x.person)}>{x.name}</a> <StatusChip status={x.status} />
              <div><strong>{x.text}</strong></div>
              <div class="small">{x.summary} <span class="muted">({fmtDate(x.date)})</span></div>
            </li>
          ))}
        </ul>
      )}
      <p class="muted small">
        Worked out {fmtDate(d.generated)}. <a href={dataUrl('fairness.json')} target="_blank" rel="noopener">Data file</a>,{' '}
        <a href={SCORING_URL} target="_blank" rel="noopener">scoring rules</a>, <a href={d.callsConfig} target="_blank" rel="noopener">list of close calls</a>.
        Delegates are counted with the House.
      </p>
    </article>
  );
}

function ScoreRow({ g, k }: { g: FairGroup; k: MeterKey }) {
  const m = g.meters[k];
  return (
    <div class="fair-row">
      <span class="fair-party"><PartyTag party={g.party} /> {partyName(g.party)}</span>
      {m.median == null ? <span class="muted fair-none">no scores yet</span> : (
        <>
          <a class="fair-num" href={dataUrl('fairness.json')} target="_blank" rel="noopener">{Math.round(m.median)}</a>
          {m.small ? <span class="muted small fair-none">too few to compare</span> : (
            <svg class="fair-bar" viewBox="0 0 200 14" preserveAspectRatio="none" role="img"
              aria-label={`Middle half: ${Math.round(m.low!)} to ${Math.round(m.high!)} out of 100`}>
              <rect x="0" y="5" width="200" height="4" class="meter-track" />
              <rect x={2 * m.low!} y="3" width={Math.max(2, 2 * (m.high! - m.low!))} height="8" class={`fair-fill party-${g.party.toLowerCase()}`} />
              <rect x={Math.min(199, 2 * m.median)} y="0" width="1" height="14" class="fair-mid" />
            </svg>
          )}
        </>
      )}
      <span class="muted small fair-n">{m.scored} of {g.members} scored</span>
    </div>
  );
}

function PromiseTable({ groups }: { groups: FairnessFile['groups'] }) {
  const file = dataUrl('fairness.json');
  const statuses = Object.keys(SCORING.promises.labels);
  const none = (g: FairGroup) => g.promises.reviewed - (g.promises.outcomes.ok ?? 0);
  return (
    <div class="table-wrap" tabIndex={0} role="region" aria-label="Promise statuses by party">
      <table class="fair-t">
        <thead><tr><th scope="col">Count</th>{groups.map((g) => <th scope="col" key={g.id}>{partyName(g.party)}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Members reviewed</th>{groups.map((g) => <td key={g.id}><a href={file} target="_blank" rel="noopener">{g.promises.reviewed} of {g.members}</a>{g.promises.small && <div class="muted small">too few to compare</div>}</td>)}</tr>
          <tr><th scope="row">With no promises to check</th>{groups.map((g) => <td key={g.id}>{none(g)}</td>)}</tr>
          <tr><th scope="row">Promises tracked</th>{groups.map((g) => <td key={g.id}>{g.promises.promises}</td>)}</tr>
          {statuses.map((s) => <tr key={s}><th scope="row"><StatusChip status={s} /></th>{groups.map((g) => <td key={g.id}>{g.promises.byStatus[s] ?? 0}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

function CoverageTable({ groups }: { groups: FairnessFile['groups'] }) {
  const file = dataUrl('fairness.json');
  return (
    <div class="table-wrap" tabIndex={0} role="region" aria-label="Coverage by party">
      <table class="fair-t">
        <thead><tr><th scope="col">Coverage</th>{groups.map((g) => <th scope="col" key={g.id}>{partyName(g.party)}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Members</th>{groups.map((g) => <td key={g.id}><a href={file} target="_blank" rel="noopener">{g.members}</a></td>)}</tr>
          <tr><th scope="row">Promises reviewed</th>{groups.map((g) => <td key={g.id}>{g.promises.reviewed}</td>)}</tr>
          <tr><th scope="row">With a news summary</th>{groups.map((g) => <td key={g.id}>{g.news.withSummary}</td>)}</tr>
          <tr><th scope="row">With any news stories</th>{groups.map((g) => <td key={g.id}>{g.news.withStories}</td>)}</tr>
          <tr><th scope="row">Stories for the middle member</th>{groups.map((g) => <td key={g.id}>{Math.round(g.news.medianStories)}</td>)}</tr>
        </tbody>
      </table>
    </div>
  );
}

function Call({ c }: { c: FairCall }) {
  const min = SCORING.rules.promise_adherence.min_promises;
  return (
    <section class="card call">
      <h3><PartyTag party={c.party} /> <a href={memberHref(c.person)}>{c.name}</a>{!c.current && <span class="muted"> (no longer in Congress)</span>}</h3>
      <p><strong>{c.call}</strong></p>
      {c.promises.map((p) => <p class="small" key={p.id}><StatusChip status={p.status} /> <a href={p.source} target="_blank" rel="noopener">{p.text}</a></p>)}
      <p class="small"><strong>Why:</strong> {c.why}</p>
      <p class="small"><strong>The other view:</strong> {c.other}</p>
      {c.alternative && c.score != null && (
        <p class="small"><strong>Difference it makes:</strong> promise score is <a href={dataUrl('fairness.json')} target="_blank" rel="noopener">{Math.round(c.score)}</a>;{' '}
          {c.alternative === 'leave_out' ? 'without these promises' : 'with the other view'} it would be{' '}
          {c.scoreOther == null ? `“not enough data”, because fewer than ${min} promises would be left` : <strong>{Math.round(c.scoreOther)}</strong>}.</p>
      )}
    </section>
  );
}

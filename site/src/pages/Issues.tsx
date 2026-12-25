import { useState } from 'preact/hooks';
import { dataUrl, ready, useAlliesSummary, useIssueMap, useIssues, usePolls } from '../data';
import { MeterBar } from '../components/Meter';
import { PartyTag, PersonLink } from '../components/bits';
import { fmtDate, ordinal, rollCallName, STAGE_TEXT } from '../format';
import type { AlliesSummary, Issue, IssueBill, IssueMapFile, IssueVote, Poll, PollsFile } from '../types';

const issueHref = (id: string) => `#/issues/${encodeURIComponent(id)}`;
const AWAITING = 'Awaiting first poll update. Poll results are gathered monthly from Pew, Gallup, YouGov and AP-NORC by a scheduled Claude task on the 1st of each month; nothing is shown until real numbers are recorded.';

export function Issues({ id }: { id?: string }) {
  const issues = useIssues();
  const polls = usePolls();
  const pf = ready(polls);
  const map = useIssueMap(), allies = useAlliesSummary();
  const imap = ready(map), summary = ready(allies);
  if ([issues, polls, map, allies].some((l) => l.state === 'loading')) return <p class="muted">Loading issues…</p>;
  if (issues.state !== 'ready') return <p class="error">Could not load issues.json ({issues.state === 'error' ? issues.message : ''}).</p>;
  const f = issues.data;
  if (id) {
    const issue = f.issues.find((i) => i.id === id);
    if (!issue) return <p class="note">No issue called “{id}”. <a href="#/issues">All issues</a>.</p>;
    return <IssueDetail issue={withDirection(issue, summary)} polls={pf} map={imap} summary={summary} congress={f.congress} />;
  }
  return (
    <>
      <h1>Issues: public opinion vs. what Congress does</h1>
      <p class="muted">
        For each issue, what Americans say in polls next to what Congress has actually done this Congress (the {ordinal(f.congress)}):
        bills introduced, how far they got, and floor votes. The issue list and matching words are in{' '}
        <a href={f.config} target="_blank" rel="noopener">config/issues.yaml</a>.
      </p>
      {!pf && <p class="note small">{AWAITING}</p>}
      <div class="issue-grid">
        {f.issues.map((i) => {
          const op = pf?.issues?.[i.id];
          const n = pf?.polls.filter((p) => p.issue === i.id).length ?? 0;
          return (
            <a class="issue-card" key={i.id} href={issueHref(i.id)}>
              <h2>{i.name}</h2>
              {i.description && <p class="muted small">{i.description}</p>}
              <div class="issue-sides">
                <div>
                  <div class="side-label">Public opinion</div>
                  {op?.summary ? <p class="small">{op.summary}</p> : <p class="muted small">{pf ? (n ? `${n} polls` : 'No polls recorded yet.') : 'Awaiting first poll update.'}</p>}
                </div>
                <div>
                  <div class="side-label">Congress</div>
                  <p class="small">
                    <strong>{i.counts.bills}</strong> bills · <strong>{i.counts.withFloorVote}</strong> got a floor vote ·{' '}
                    <strong>{i.counts.byStage.became_law ?? 0}</strong> became law
                  </p>
                  <StageBar counts={i.counts.byStage} total={i.counts.bills} />
                  {imap?.issues[i.id] && <VoteDirection issue={withDirection(i, summary)} map={imap} />}
                </div>
              </div>
            </a>
          );
        })}
      </div>
      <p class="muted small">
        Data: <a href={dataUrl('issues.json')} target="_blank" rel="noopener">issues.json</a> (updated {fmtDate(f.generated)}), built from Congress.gov bills and official roll calls
        {pf ? <> · <a href={dataUrl('ai/polls.json')} target="_blank" rel="noopener">ai/polls.json</a> (updated {fmtDate(pf.generated)})</> : ''}.
      </p>
    </>
  );
}

function StageBar({ counts, total }: { counts: Record<string, number>; total: number }) {
  if (!total) return null;
  const order = ['introduced', 'committee_action', 'reported', 'passed_one_chamber', 'passed_both', 'became_law'];
  return (
    <div class="stage-bar" role="img" aria-label={order.map((s) => `${STAGE_TEXT[s]}: ${counts[s] ?? 0}`).join(', ')}>
      {order.map((s, i) => (counts[s] ? <span key={s} class={`sb sb-${i}`} style={{ flexGrow: counts[s] }} title={`${STAGE_TEXT[s]}: ${counts[s]}`} /> : null))}
    </div>
  );
}

function IssueDetail({ issue, polls, map, summary, congress }: { issue: Issue; polls: PollsFile | null; map: IssueMapFile | null; summary: AlliesSummary | null; congress: number }) {
  const mine = (polls?.polls ?? []).filter((p) => p.issue === issue.id).sort((a, b) => b.fieldDates.end.localeCompare(a.fieldDates.end));
  const src = dataUrl('issues.json');
  return (
    <article>
      <p class="crumbs small"><a href="#/issues">Issues</a> ›</p>
      <h1>{issue.name}</h1>
      {issue.description && <p class="muted">{issue.description}</p>}
      <div class="grid2">
        <section class="card">
          <h2>Public opinion</h2>
          {!polls ? <p class="muted">{AWAITING}</p> : (
            <>
              {polls.issues?.[issue.id]?.summary && <p>{polls.issues[issue.id].summary}</p>}
              {mine.length === 0 ? <p class="muted">No polls recorded for this issue yet.</p> : mine.map((p) => <PollCard key={p.id} p={p} />)}
              <p class="muted small">{polls.method} <a href={dataUrl('ai/polls.json')} target="_blank" rel="noopener">Data file</a>.</p>
            </>
          )}
        </section>
        <section class="card">
          <h2>What Congress has done</h2>
          <table class="kvt">
            <tbody>
              <tr><th>Bills on this issue</th><td><a href={src} target="_blank" rel="noopener">{issue.counts.bills}</a></td></tr>
              {Object.entries(issue.counts.byStage).map(([s, n]) => (
                <tr key={s}><th class="sub-th">{STAGE_TEXT[s] ?? s}</th><td><a href={src} target="_blank" rel="noopener">{n}</a></td></tr>
              ))}
              <tr><th>Bills that got a floor vote</th><td><a href={src} target="_blank" rel="noopener">{issue.counts.withFloorVote}</a></td></tr>
              <tr><th>Roll-call votes on them</th><td><a href={src} target="_blank" rel="noopener">{issue.counts.floorVotes}</a></td></tr>
              <tr><th>“Major” bills</th><td><a href={src} target="_blank" rel="noopener">{issue.counts.major}</a></td></tr>
            </tbody>
          </table>
          <StageBar counts={issue.counts.byStage} total={issue.counts.bills} />
          <p class="muted small">
            Matched by title words ({issue.keywords.slice(0, 8).join(', ')}{issue.keywords.length > 8 ? '…' : ''}) within the policy areas{' '}
            {issue.policyAreas.join(', ')}. Matching is automatic and can include a few off-topic bills.
          </p>
        </section>
      </div>
      <OpinionVsAction issue={issue} polls={polls} map={map} summary={summary} congress={congress} />
      <h2>Bills and votes</h2>
      <BillList bills={issue.bills} total={issue.counts.bills} />
    </article>
  );
}

function PollCard({ p }: { p: Poll }) {
  return (
    <div class="poll">
      <p><strong>{p.pollster}</strong> <span class="muted small">· {fmtDate(p.fieldDates.start)} – {fmtDate(p.fieldDates.end)}
        {p.sample.size ? ` · ${p.sample.size.toLocaleString()} ${p.sample.population ?? ''}` : ''}{p.sample.marginOfError != null ? ` · ±${p.sample.marginOfError} pts` : ''}</span></p>
      <p class="small">“{p.question}”</p>
      <table class="hbars">
        <tbody>
          {p.results.map((r) => (
            <tr key={r.answer}><th>{r.answer}</th><td class="hb-cell"><span class="hb" style={{ width: `${r.pct}%` }} /></td>
              <td class="num"><a href={p.url} target="_blank" rel="noopener">{r.pct}%</a></td></tr>
          ))}
        </tbody>
      </table>
      {(p.related.bills.length > 0 || p.related.note) && <p class="muted small">Related in Congress: {p.related.bills.join(', ')}{p.related.note ? ` — ${p.related.note}` : ''}</p>}
      <p class="small"><a href={p.url} target="_blank" rel="noopener">Source</a></p>
    </div>
  );
}

const PAGE = 15;

function BillList({ bills, total }: { bills: IssueBill[]; total: number }) {
  const [limit, setLimit] = useState(PAGE);
  if (!bills.length) return <p class="muted">No bills matched.</p>;
  return (
    <>
      <p class="muted small">Showing the {bills.length} most advanced of {total} bills (major bills first). Every result links to the official record.</p>
      <table class="bills-t">
        <thead><tr><th>Bill</th><th>Stage</th><th>Sponsor</th><th>Floor votes</th></tr></thead>
        <tbody>
          {bills.slice(0, limit).map((b) => (
            <tr key={b.id}>
              <td>
                <a href={b.url} target="_blank" rel="noopener"><strong>{b.label}</strong></a>{' '}
                {b.popularTitle && <strong>{b.popularTitle}. </strong>}{b.title}
                {b.major && <span class="tag-major" title="Meets a rule in config/major_bills.yaml">major</span>}
                {b.latestAction && <div class="muted small">{fmtDate(b.latestAction.date)}: {b.latestAction.text}</div>}
                {b.cosponsorCount != null && <div class="muted small"><a href={`${b.url}/cosponsors`} target="_blank" rel="noopener">{b.cosponsorCount} cosponsors</a>
                  {b.cosponsorParties && Object.keys(b.cosponsorParties).length > 0 && ` (${Object.entries(b.cosponsorParties).map(([k, n]) => `${n} ${k}`).join(', ')})`}</div>}
              </td>
              <td><span class={`stage stage-${b.stage}`}>{STAGE_TEXT[b.stage] ?? b.stage}</span></td>
              <td>{b.sponsor ? <PersonLink id={b.sponsor} /> : '—'}{b.sponsorParty && <span class="muted small"> ({b.sponsorParty})</span>}</td>
              <td>
                {b.votes.length === 0 ? <span class="muted">none</span> : (
                  <ul class="plain small">
                    {b.votes.map((v) => (
                      <li key={v.id}>
                        <a href={v.source} target="_blank" rel="noopener">{v.chamber === 'house' ? 'House' : 'Senate'} {fmtDate(v.date)}: {v.result}</a>
                        {v.totals && <span class="muted"> {v.totals.yea}–{v.totals.nay}</span>}
                        <div class="muted">{v.question}</div>
                      </li>
                    ))}
                    {b.voteCount > b.votes.length && <li class="muted">+{b.voteCount - b.votes.length} earlier votes</li>}
                  </ul>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {bills.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, bills.length - limit)} more</button>}
    </>
  );
}

/** issues.json carries pro/con labels from the nightly run on; until then take them from allies/summary.json. */
const withDirection = (i: Issue, s: AlliesSummary | null): Issue => {
  const x = s?.issues.find((y) => y.id === i.id);
  return { ...i, proMeans: i.proMeans ?? x?.proMeans ?? null, conMeans: i.conMeans ?? x?.conMeans ?? null };
};

const PASSED = /passed|agreed|adopted|confirmed|overridden|sustained/i;

function voteLookup(issue: Issue) {
  const m = new Map<string, IssueVote & { bill: IssueBill }>();
  for (const b of issue.bills) for (const v of b.votes) m.set(v.id, { ...v, bill: b });
  return m;
}

/** Of the roll calls mapped to this issue (ai/issue_map.json), how many went the "pro" way. */
function VoteDirection({ issue, map }: { issue: Issue; map: IssueMapFile }) {
  const mapped = map.issues[issue.id]?.votes ?? [];
  const lookup = voteLookup(issue);
  const known = mapped.map((e) => ({ e, v: lookup.get(e.id) })).filter((x) => x.v);
  const proWon = known.filter(({ e, v }) => PASSED.test(v!.result) === (e.proPosition === 'Y')).length;
  if (known.length === 0) return null;
  return <p class="small">Mapped votes: <strong>{proWon}</strong> of {known.length} went toward “{issue.proMeans ?? 'pro'}”</p>;
}

/** "hr1234-119" -> "HR1234", with the Congress named when it is an earlier one (numbers start again each time). */
function mappedBillName(id: string, congress: number) {
  const [bill, n] = id.split('-');
  return bill.toUpperCase() + (Number(n) !== congress ? ` (${ordinal(Number(n))} Congress)` : '');
}

function OpinionVsAction({ issue, polls, map, summary, congress }: { issue: Issue; polls: PollsFile | null; map: IssueMapFile | null; summary: AlliesSummary | null; congress: number }) {
  const m = map?.issues[issue.id];
  const lookup = voteLookup(issue);
  const latest = (polls?.polls ?? []).filter((p) => p.issue === issue.id).sort((a, b) => b.fieldDates.end.localeCompare(a.fieldDates.end))[0];
  const party = summary?.issues.find((i) => i.id === issue.id)?.byParty ?? {};
  const votes = (m?.votes ?? []).map((e) => ({ e, v: lookup.get(e.id) }));
  return (
    <section class="card">
      <h2>Opinion vs. action</h2>
      <p class="muted small">
        Direction used on this site: <strong>pro = {issue.proMeans ?? '—'}</strong>; con = {issue.conMeans ?? '—'} (set in{' '}
        <a href="https://github.com/mattridenour56/politics-dashboard/blob/main/config/issues.yaml" target="_blank" rel="noopener">config/issues.yaml</a>; a direction, not a judgment).
      </p>
      <div class="grid2">
        <div>
          <h3>What the public said (latest poll)</h3>
          {latest ? (
            <p class="small"><strong>{latest.pollster}</strong>, {fmtDate(latest.fieldDates.end)}: “{latest.question}”{' '}
              {latest.results.map((r, i) => <>{i > 0 && ' · '}{r.answer} <a href={latest.url} target="_blank" rel="noopener">{r.pct}%</a></>)}</p>
          ) : <p class="muted small">{polls ? 'No poll recorded for this issue yet.' : 'Awaiting first poll update.'}</p>}
          <h3>Where members stand</h3>
          {Object.keys(party).length === 0 ? <p class="muted small">Not computed yet (needs mapped votes or bills).</p> : (
            <table class="kvt small">
              <tbody>
                {Object.entries(party).map(([pt, x]) => (
                  <tr key={pt}><th><PartyTag party={pt} /> average ({x.members} members)</th>
                    <td><a href={dataUrl('allies/summary.json')} target="_blank" rel="noopener"><MeterBar score={x.average} neutral size="sm" /></a></td></tr>
                ))}
              </tbody>
            </table>
          )}
          <p class="muted small">Alignment toward “{issue.proMeans}”: 100 = every counted vote, bill and caucus went that way. Each member's own score is on their page under Issue allies.</p>
        </div>
        <div>
          <h3>How Congress voted on it</h3>
          {!map ? <p class="muted small">Awaiting the first monthly issue map.</p> : votes.length === 0 ? <p class="muted small">No roll calls mapped to this issue yet.</p> : (
            <table class="bills-t small">
              <thead><tr><th>Vote</th><th>Pro side</th><th>Result</th></tr></thead>
              <tbody>
                {votes.map(({ e, v }) => {
                  const won = v ? PASSED.test(v.result) === (e.proPosition === 'Y') : null;
                  return (
                    <tr key={e.id}>
                      <td>{v ? <>{v.chamber === 'house' ? 'House' : 'Senate'} {fmtDate(v.date)}: <a href={v.bill.url} target="_blank" rel="noopener">{v.bill.label}</a> {v.question}</> : rollCallName(e.id)}
                        <div class="muted">{e.why}</div></td>
                      <td>{e.proPosition === 'Y' ? 'Yea' : 'Nay'}</td>
                      <td><a href={v?.source ?? e.source} target="_blank" rel="noopener">{v ? `${v.result}${v.totals ? ` ${v.totals.yea}–${v.totals.nay}` : ''}` : 'roll call'}</a>
                        {won != null && <div><strong>{won ? 'went pro' : 'went con'}</strong></div>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {m && m.bills.length > 0 && (
            <p class="small">Mapped bills: {m.bills.filter((b) => b.stance === 'pro').length} pro, {m.bills.filter((b) => b.stance === 'con').length} con
              {' '}({m.bills.map((b, i) => <>{i > 0 && ', '}<a href={b.source} target="_blank" rel="noopener">{mappedBillName(b.id, congress)}</a> <span class="muted">{b.stance}</span></>)}).</p>
          )}
          {m?.caucuses && m.caucuses.length > 0 && <p class="small">Caucuses: {m.caucuses.map((c) => `${c.id} (${c.stance})`).join(', ')}.</p>}
          {m?.note && <p class="muted small">{m.note}</p>}
          {map && <p class="muted small">From the monthly <a href={dataUrl('ai/issue_map.json')} target="_blank" rel="noopener">issue map</a> (through {map.month}), written by a scheduled Claude task; each entry says why it counts.</p>}
        </div>
      </div>
    </section>
  );
}

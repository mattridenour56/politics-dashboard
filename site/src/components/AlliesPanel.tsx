import { SCORING_URL } from '../config';
import { useCore } from '../context';
import { dataUrl, ready, useAllies, useIssueMap } from '../data';
import { fmtDate, rollCallName } from '../format';
import { groupHref, memberHref } from '../router';
import { PartyTag } from './bits';
import { MeterBar } from './Meter';
import type { AllyIssue, IssueMapFile } from '../types';

/** Per issue: alignment toward the issue's "pro" direction, and top allies (allies/{id}.json). */
export function AlliesPanel({ id }: { id: string }) {
  const f = useAllies(id);
  const map = ready(useIssueMap());
  if (f.state === 'loading') return <p class="muted">Loading…</p>;
  if (f.state === 'error') {
    return <p class="muted">Not computed yet. It needs the monthly issue map (which votes and bills belong to each issue), written by a scheduled Claude task, and then the nightly data run.</p>;
  }
  const d = f.data;
  const active = d.issues.filter((i) => i.activity.votes.length + i.activity.bills.length + i.activity.caucuses.length > 0);
  const quiet = d.issues.filter((i) => !active.includes(i));
  return (
    <>
      <p class="muted small">
        For each issue, which way their votes, cosponsorships and caucuses went (100 = always toward the first label, 0 = always
        toward the second; neither is “better”), and the members who most often did the same things.
      </p>
      {active.length === 0 && <p class="muted">No mapped votes, bills or caucuses on any tracked issue for this member yet.</p>}
      {active.map((i) => <IssueAllies key={i.id} i={i} map={map} file={dataUrl(`allies/${id}.json`)} />)}
      {quiet.length > 0 && <p class="muted small">No mapped activity yet on: {quiet.map((i) => i.name).join(', ')}.</p>}
      <p class="muted small">
        Which votes and bills count, and which side is “pro”, comes from the monthly <a href={dataUrl('ai/issue_map.json')} target="_blank" rel="noopener">issue map</a>
        {d.issueMapGenerated && ` (updated ${fmtDate(d.issueMapGenerated)})`}; the math and weights are in{' '}
        <a href={SCORING_URL} target="_blank" rel="noopener">config/scoring.yaml → allies</a>. <a href={dataUrl(`allies/${id}.json`)} target="_blank" rel="noopener">Data file</a>.
      </p>
    </>
  );
}

function IssueAllies({ i, map, file }: { i: AllyIssue; map: IssueMapFile | null; file: string }) {
  const { byId } = useCore();
  const m = map?.issues[i.id];
  const vSrc = new Map((m?.votes ?? []).map((v) => [v.id, v]));
  const bSrc = new Map((m?.bills ?? []).map((b) => [b.id, b]));
  const a = i.alignment;
  return (
    <section class="ally-issue">
      <h3><a href={`#/issues/${i.id}`}>{i.name}</a></h3>
      <div class="ally-align">
        <span class="small">Toward <strong>{i.proMeans ?? 'pro'}</strong></span>
        <MeterBar score={a.score} neutral />
        <span class="small muted">← 0 = {i.conMeans ?? 'con'}</span>
      </div>
      <p class="small">{a.explanation}</p>
      <details class="small">
        <summary>What was counted</summary>
        <ul class="plain">
          {i.activity.votes.map((v) => {
            const e = vSrc.get(v.id);
            return <li key={v.id}><a href={e?.source} target="_blank" rel="noopener">{rollCallName(v.id)}</a>: voted {v.position === 'Y' ? 'Yea' : 'Nay'} → <strong>{v.pro ? 'pro' : 'con'}</strong>{e && <span class="muted"> — {e.why}</span>}</li>;
          })}
          {i.activity.bills.map((b) => {
            const e = bSrc.get(b.id);
            return <li key={b.id}><a href={e?.source} target="_blank" rel="noopener">{b.id}</a>: (co)sponsored → <strong>{b.stance}</strong>{e && <span class="muted"> — {e.why}</span>}</li>;
          })}
          {i.activity.caucuses.map((c) => <li key={c.id}>Member of caucus <a href={groupHref('caucus', c.id)}>{c.id}</a> → <strong>{c.stance}</strong></li>)}
        </ul>
      </details>
      {i.allies.length === 0 ? <p class="muted small">No allies yet: nobody shares enough of these votes, bills or caucuses.</p> : (
        <table class="allies-t small">
          <thead><tr><th>Top allies</th><th>Score</th><th>Why</th></tr></thead>
          <tbody>
            {i.allies.map((x) => {
              const p = byId.get(x.id);
              return (
                <tr key={x.id}>
                  <td class="nowrap">{p ? <><PartyTag party={p.party} /> <a href={memberHref(x.id)}>{p.name}</a></> : x.id}</td>
                  <td class="num"><a href={file} target="_blank" rel="noopener" title="Inputs in the data file">{Math.round(x.score)}</a></td>
                  <td>{x.why}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

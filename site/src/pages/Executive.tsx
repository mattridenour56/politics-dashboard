import { useEffect, useMemo, useState } from 'preact/hooks';
import { useCore } from '../context';
import { dataUrl, loadJson, ready, useExecSummary } from '../data';
import { fmtDate } from '../format';
import { memberHref } from '../router';
import { Ext, PartyTag, Photo } from '../components/bits';
import { ExecActions, ExecRow, Searches } from '../components/ExecActions';
import { Panel } from '../components/Panel';
import type { ExecItem, Person } from '../types';

const plural = (word: string, n: number) => (n === 1 ? word : word === 'memorandum' ? 'memoranda' : `${word}s`);

export function Executive() {
  const { index, groups } = useCore();
  const people = index.people.filter((p) => p.chamber === 'executive');
  const summary = useExecSummary();
  const sum = ready(summary);
  const [detail, setDetail] = useState<Record<string, Person>>({});
  const [view, setView] = useState<'people' | 'all'>('people');
  useEffect(() => {
    // Executive files are small (a few KB each), so load them all for the cards.
    people.forEach((p) => loadJson<Person>(`people/${p.id}.json`).then((d) => setDetail((x) => ({ ...x, [p.id]: d })), () => undefined));
  }, [index]);
  const byId = useMemo(() => new Map((sum?.people ?? []).map((s) => [s.id, s])), [sum]);

  // One combined timeline: each person's latest non-routine actions, newest first.
  const merged = useMemo(() => {
    const rows: { who: string; it: ExecItem }[] = [];
    for (const s of sum?.people ?? []) for (const it of s.latest) rows.push({ who: s.id, it });
    return rows.sort((a, b) => (b.it.date ?? '').localeCompare(a.it.date ?? ''));
  }, [sum]);

  if (summary.state === 'loading') return <p class="muted">Loading…</p>;

  return (
    <>
      <h1>President and cabinet</h1>
      <p class="muted">
        Policy actions from the <a href="https://www.federalregister.gov/" target="_blank" rel="noopener">Federal Register</a>
        {sum && <> since {fmtDate(sum.since)} (last {sum.days} days, updated {fmtDate(sum.generated)})</>}: the President's executive orders,
        memoranda and proclamations, and each department's final and proposed rules and significant notices.
        People: <Ext href={groups?.sources?.executive ?? 'https://www.whitehouse.gov/administration/the-cabinet/'}>whitehouse.gov</Ext>, kept in{' '}
        <a href="https://github.com/mattridenour56/politics-dashboard/blob/main/config/executive.yaml" target="_blank" rel="noopener">config/executive.yaml</a>.
      </p>
      {summary.state === 'error' && <p class="note">Actions are not published yet ({summary.message}).</p>}

      <div class="toolbar">
        <fieldset class="seg"><legend class="sr">View</legend>
          <button type="button" aria-pressed={view === 'people'} onClick={() => setView('people')}>By person</button>
          <button type="button" aria-pressed={view === 'all'} onClick={() => setView('all')}>Latest across the cabinet</button>
        </fieldset>
      </div>

      {view === 'all' && sum && (
        <ul class="timeline">
          {merged.map(({ who, it }) => (
            <li key={who + it.id} class="tl-who">
              <a class="small" href={memberHref(who)}>{byId.get(who)?.name} · {byId.get(who)?.title}</a>
              <ul class="timeline"><ExecRow it={it} /></ul>
            </li>
          ))}
        </ul>
      )}

      {view === 'people' && (
        <div class="exec-list">
          {people.map((p, i) => {
            const d = detail[p.id];
            const s = byId.get(p.id);
            return (
              <section class={`exec-block ${i < 2 ? 'exec-top' : ''}`} key={p.id}>
                <a class="exec-card" href={memberHref(p.id)}>
                  <Photo src={p.photo} alt="" size={i < 2 ? 56 : 40} />
                  <div>
                    <div class="exec-role muted small">{p.role}</div>
                    <div class="exec-name">{p.party && <PartyTag party={p.party} />} {p.name}</div>
                    {(s?.department ?? d?.department) && <div class="small">{s?.department ?? d?.department}</div>}
                    {d?.verify && <div class="muted small" title={d.verifyNote ?? ''}>details being checked</div>}
                  </div>
                </a>
                <div class="exec-actions">
                  {!s ? <p class="muted small">{sum ? 'No actions file.' : 'Loading actions…'}</p> : s.total === 0 ? (
                    <p class="muted small">No Federal Register documents in the last {sum!.days} days{s.searches.length ? '' : ' (this office does not publish under its own agency)'}.</p>
                  ) : (
                    <>
                      <p class="small">
                        {Object.entries(s.counts).map(([k, n], j) => <span key={k}>{j > 0 && ' · '}<strong>{n}</strong> {plural((sum!.kinds[k] ?? k).toLowerCase(), n)}</span>)}
                        {s.routine > 0 && <span class="muted"> ({s.routine} routine)</span>}
                        {s.stale && <span class="muted"> — last update failed, older list</span>}
                      </p>
                      <ul class="timeline compact">{s.latest.map((it) => <ExecRow key={it.id} it={it} />)}</ul>
                      <Panel title={`All ${s.total} actions`}>{() => <ExecActions id={p.id} />}</Panel>
                      <p class="muted small">Source: <Searches s={s.searches} /></p>
                    </>
                  )}
                </div>
              </section>
            );
          })}
        </div>
      )}
      <p class="muted small">Data: <a href={dataUrl('executive/summary.json')} target="_blank" rel="noopener">executive/summary.json</a> and one file per person. News for each official is on their own page.</p>
    </>
  );
}

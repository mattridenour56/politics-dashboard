import { useMemo } from 'preact/hooks';
import { SCORING } from '../config';
import { useCore } from '../context';
import { dataUrl, ready, useMajorBills, useTodayAi, useVotes } from '../data';
import { ago, fmtDate, fmtDateTime, seat, STAGE_TEXT } from '../format';
import { memberHref } from '../router';
import { useSettings } from '../store';
import { missedSince } from '../votes';
import { InDC, PartyTag } from '../components/bits';
import type { IndexPerson, TodayChamber } from '../types';

export function Home() {
  const { today, byId, meta, index } = useCore();
  const settings = useSettings();
  const major = useMajorBills();
  const votes = useVotes(['house', 'senate']);
  const monthStart = (today?.date ?? new Date().toISOString().slice(0, 10)).slice(0, 8) + '01';
  const missed = useMemo(() => {
    const v = ready(votes);
    return v ? missedSince(Object.values(v), monthStart) : null;
  }, [votes, monthStart]);

  const votedToday = (chamber: 'house' | 'senate') => {
    if (!today) return null;
    const ppl = index.people.filter((p) => p.chamber === chamber);
    const yes = ppl.filter((p) => today.members[p.id] === true);
    const no = ppl.filter((p) => today.members[p.id] === false);
    return { yes, no };
  };

  return (
    <>
      <h1>Today{today && <span class="muted h-sub"> · {fmtDate(today.date)}</span>}</h1>

      <TodayInCongress />

      {settings.watchlist.length > 0 && (
        <section class="card">
          <h2>My watchlist</h2>
          <ul class="chips">
            {settings.watchlist.map((id) => byId.get(id)).filter((p): p is IndexPerson => !!p).map((p) => (
              <li key={p.id}>
                <a href={memberHref(p.id)}><PartyTag party={p.party} /> {p.name}</a>
                {today && <InDC voted={today.members[p.id]} date={today.date} />}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div class="grid2">
        {(['house', 'senate'] as const).map((ch) => {
          const c = today?.chambers[ch];
          const vt = votedToday(ch);
          return (
            <section class="card" key={ch}>
              <h2>{ch === 'house' ? 'House' : 'Senate'}</h2>
              {!c ? <p class="muted">“In DC today” data is not available yet.</p> : (
                <>
                  <p class="big">
                    <SessionText c={c} />
                  </p>
                  {c.note && <p class="muted small">{c.note}</p>}
                  <p>
                    <a href={c.source ?? dataUrl('today.json')} target="_blank" rel="noopener">
                      {c.votesToday} roll-call vote{c.votesToday === 1 ? '' : 's'} today
                    </a>
                  </p>
                  {vt && c.votesToday > 0 && (
                    <details>
                      <summary>
                        <a href={dataUrl('today.json')} target="_blank" rel="noopener">{vt.yes.length} voted</a>,{' '}
                        <a href={dataUrl('today.json')} target="_blank" rel="noopener">{vt.no.length} missed every vote</a>
                      </summary>
                      {vt.no.length > 0 && <><h3 class="small">Missed every vote today</h3><PeopleInline people={vt.no} /></>}
                      <h3 class="small">Voted today</h3>
                      <PeopleInline people={vt.yes} />
                    </details>
                  )}
                  {c.rollCalls && c.rollCalls.length > 0 && (
                    <details>
                      <summary>Today's roll calls</summary>
                      <ul class="plain">
                        {c.rollCalls.map((r) => (
                          <li key={r.id}>
                            <span class="muted mono">{r.time}</span> {r.question}{r.bill ? ` — ${r.bill}` : ''}:{' '}
                            <a href={r.source} target="_blank" rel="noopener">{r.result}</a>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </>
              )}
            </section>
          );
        })}
      </div>

      <div class="grid2">
        <section class="card">
          <h2>Latest major bills</h2>
          {major.state === 'loading' && <p class="muted">Loading…</p>}
          {major.state === 'error' && <p class="muted">Major-bill list not available ({major.message}).</p>}
          {major.state === 'ready' && (
            <>
              <ul class="plain bills">
                {major.data.bills.slice(0, SCORING.dashboard.home_major_bills_n).map((b) => (
                  <li key={b.id}>
                    <a href={b.url} target="_blank" rel="noopener"><strong>{b.label}</strong></a> {b.title.length > 120 ? b.title.slice(0, 117) + '…' : b.title}
                    <div class="muted small">
                      <span class={`stage stage-${b.stage}`}>{STAGE_TEXT[b.stage] ?? b.stage}</span>
                      {b.latestAction && <> · {fmtDate(b.latestAction.date)}: {b.latestAction.text}</>}
                    </div>
                  </li>
                ))}
              </ul>
              <p class="small"><a href={major.data.config} target="_blank" rel="noopener">What counts as major</a> · <a href={dataUrl('major_bills.json')} target="_blank" rel="noopener">all {major.data.bills.length}</a></p>
            </>
          )}
        </section>

        <section class="card">
          <h2>Most missed votes this month</h2>
          <p class="muted small">Roll calls since {fmtDate(monthStart)} where the member did not vote.</p>
          {votes.state === 'loading' && <p class="muted">Counting votes…</p>}
          {votes.state === 'error' && <p class="muted">Vote files not available ({votes.message}).</p>}
          {missed && (missed.length === 0 ? <p class="muted">No missed votes this month.</p> : (
            <ol class="ranked">
              {missed.slice(0, SCORING.dashboard.home_missed_votes_top_n).map((m) => {
                const p = byId.get(m.id);
                const ch = m.id && p?.chamber === 'senate' ? 'senate' : 'house';
                return (
                  <li key={m.id}>
                    <a href={memberHref(m.id)}>{p ? <><PartyTag party={p.party} /> {p.name}</> : m.id}</a>
                    <span class="muted small"> {p ? seat(p) : ''}</span>
                    <a class="num" href={dataUrl(`votes/${ch}-119.json`)} target="_blank" rel="noopener"
                      title={`Missed ${m.missed} of ${m.held} roll calls. Source: vote file`}>{m.missed} of {m.held}</a>
                  </li>
                );
              })}
            </ol>
          ))}
        </section>
      </div>

      <section class="card">
        <h2>Last updated</h2>
        {!meta ? <p class="muted">Status file not available.</p> : (
          <table class="status">
            <thead><tr><th>Source</th><th>Status</th><th>Last success</th><th>Items</th></tr></thead>
            <tbody>
              {Object.entries(meta.sources).map(([k, s]) => (
                <tr key={k}>
                  <td>{k.replace(/_/g, ' ')}</td>
                  <td>{s.status === 'ok' ? '✓ ok' : <span class="error">✗ {s.status}</span>}{s.warnings.length > 0 && <span class="muted small"> · {s.warnings.length} note{s.warnings.length > 1 ? 's' : ''}</span>}</td>
                  <td title={s.lastSuccess ?? ''}>{fmtDateTime(s.lastSuccess)} <span class="muted small">({ago(s.lastSuccess)})</span></td>
                  <td><a href={dataUrl('meta.json')} target="_blank" rel="noopener">{s.items ?? '—'}</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}

function SessionText({ c }: { c: TodayChamber }) {
  const text = c.inSession == null ? 'Session status unknown' : c.inSession ? (c.proForma ? 'Pro forma session only' : 'In session') : 'Not in session';
  return (
    <a href={c.source ?? dataUrl('today.json')} target="_blank" rel="noopener" class={`session ${c.inSession ? 'on' : ''}`}>
      <span class={`dot ${c.inSession ? 'dot-on' : 'dot-off'}`} aria-hidden="true" /> {text}
    </a>
  );
}

function PeopleInline({ people }: { people: IndexPerson[] }) {
  return (
    <p class="inline-people small">
      {people.map((p, i) => <>{i > 0 && ', '}<a href={memberHref(p.id)}>{p.name}</a> <span class="muted">({p.party}-{seat(p)})</span></>)}
    </p>
  );
}

/** "Today in Congress" summary written each morning by a Claude scheduled task (ai/today.json). */
function TodayInCongress() {
  const t = ready(useTodayAi());
  if (!t) return null;
  return (
    <section class="card today-ai">
      <h2>Today in Congress <span class="muted small">· {t.covers}</span></h2>
      <p>{t.summary}</p>
      {t.items.length > 0 && (
        <ul class="plain">
          {t.items.map((it, i) => (
            <li key={i}>{it.text}{' '}
              <span class="small">{it.sources.map((x, j) => <>{j > 0 && ' · '}<a href={x.url} target="_blank" rel="noopener">{x.title}</a></>)}</span>
            </li>
          ))}
        </ul>
      )}
      <p class="muted small">Written by a scheduled Claude task on {fmtDate(t.date)} from official floor records and roll calls; every line links to its source.{' '}
        <a href={dataUrl('ai/today.json')} target="_blank" rel="noopener">Data file</a>.</p>
    </section>
  );
}

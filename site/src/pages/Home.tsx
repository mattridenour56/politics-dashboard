import { useCore } from '../context';
import { dataUrl, useHome, useRunLog, useTodayAi } from '../data';
import { ago, congressStart, fmtDate, ordinal, seat, STAGE_TEXT } from '../format';
import { memberHref } from '../router';
import { useSettings } from '../store';
import { needsAttention, sourceHealth, taskHealth } from '../status';
import { InDC, PartyTag, PersonLink } from '../components/bits';
import type { IndexPerson, TodayAi, TodayChamber } from '../types';

export function Home() {
  const { today, byId, meta, index } = useCore();
  const settings = useSettings();
  const lists = useHome();
  const todayAi = useTodayAi();
  const log = useRunLog();

  const votedToday = (chamber: 'house' | 'senate') => {
    if (!today) return null;
    const ppl = index.people.filter((p) => p.chamber === chamber);
    const yes = ppl.filter((p) => today.members[p.id] === true);
    const no = ppl.filter((p) => today.members[p.id] === false);
    return { yes, no };
  };

  // All small files: wait for them, so the page appears once instead of jumping about.
  if ([lists, todayAi, log].some((l) => l.state === 'loading')) return <p class="muted">Loading…</p>;
  const major = lists.state === 'ready' ? lists.data.major : null;
  const missed = lists.state === 'ready' ? lists.data.missed : null;
  const trouble = [...sourceHealth(meta), ...taskHealth(log.state === 'ready' ? log.data : null)].filter((x) => needsAttention(x.health));

  return (
    <>
      <h1>Today{today && <span class="muted h-sub"> · {fmtDate(today.date)}</span>}</h1>

      {todayAi.state === 'ready' && <TodayInCongress t={todayAi.data} />}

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
          {!major ? <p class="muted">Major-bill list not available.</p> : (
            <>
              {major.bills.length === 0 && lists.state === 'ready' && (
                <p class="muted">None yet. The {ordinal(lists.data.congress)} Congress began on {fmtDate(congressStart(lists.data.congress))}; a bill is listed here after a floor vote, wide support or heavy news coverage.</p>
              )}
              <ul class="plain bills">
                {major.bills.map((b) => (
                  <li key={b.id}>
                    <a href={b.url} target="_blank" rel="noopener"><strong>{b.label}</strong></a> {b.title.length > 120 ? b.title.slice(0, 117) + '…' : b.title}
                    <div class="muted small">
                      <span class={`stage stage-${b.stage}`}>{STAGE_TEXT[b.stage] ?? b.stage}</span>
                      {b.latestAction && <> · {fmtDate(b.latestAction.date)}: {b.latestAction.text}</>}
                    </div>
                  </li>
                ))}
              </ul>
              <p class="small"><a href={major.config} target="_blank" rel="noopener">What counts as major</a> · <a href={dataUrl('major_bills.json')} target="_blank" rel="noopener">all {major.total}</a></p>
            </>
          )}
        </section>

        <section class="card">
          <h2>Most missed votes this month</h2>
          {!missed ? <p class="muted">Vote counts not available.</p> : <p class="muted small">Roll calls since {fmtDate(missed.since)} where the member did not vote.</p>}
          {missed && (missed.members.length === 0 ? <p class="muted">{missed.rollCalls === 0 ? 'No roll calls yet.' : 'No missed votes this month.'}</p> : (
            <ol class="ranked">
              {missed.members.map((m) => {
                const p = byId.get(m.id);
                const ch = p?.chamber === 'senate' ? 'senate' : 'house';
                return (
                  <li key={m.id}>
                    {p ? <a href={memberHref(m.id)}><PartyTag party={p.party} /> {p.name}</a> : <PersonLink id={m.id} tag />}
                    <span class="muted small"> {p ? seat(p) : ''}</span>
                    <a class="num" href={dataUrl(`votes/${ch}-${lists.state === 'ready' ? lists.data.congress : ''}.json`)} target="_blank" rel="noopener"
                      title={`Missed ${m.missed} of ${m.held} roll calls. Source: vote file`}>{m.missed} of {m.held}</a>
                  </li>
                );
              })}
            </ol>
          ))}
        </section>
      </div>

      <p class="small">
        {meta ? <>Data last updated {ago(meta.lastRun)}. </> : 'Update times are not available. '}
        {trouble.length > 0 ? <>{trouble.length === 1 ? '1 source is' : `${trouble.length} sources are`} behind: <a href="#/status">see status</a>.</> : <a href="#/status">Status of every source</a>}
      </p>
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
function TodayInCongress({ t }: { t: TodayAi }) {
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

import { useEffect, useRef, useState } from 'preact/hooks';
import type { IndexFile, MetersFile, TodayFile } from './types';
import { useRoute } from './router';

const ROSTER = 'https://github.com/unitedstates/congress-legislators/blob/main/legislators-current.yaml';
const CHAMBERS = [
  { id: 'executive', label: 'President & cabinet', source: 'https://www.whitehouse.gov/administration/the-cabinet/' },
  { id: 'senate', label: 'Senate', source: ROSTER },
  { id: 'house', label: 'House', source: ROSTER },
] as const;

type Load =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'ready'; data: IndexFile };

export function App() {
  const route = useRoute();
  const [load, setLoad] = useState<Load>({ state: 'loading' });
  const [query, setQuery] = useState('');
  const searchRef = useRef<HTMLInputElement>(null);
  // Optional extras: the list still works if these are missing.
  const [meters, setMeters] = useState<MetersFile | null>(null);
  const [today, setToday] = useState<TodayFile | null>(null);

  useEffect(() => {
    fetch('data/index.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<IndexFile>;
      })
      .then((data) => setLoad({ state: 'ready', data }))
      .catch((e) => setLoad({ state: 'error', message: String(e) }));
    const optional = <T,>(url: string, set: (v: T) => void) =>
      fetch(url)
        .then((r) => (r.ok ? (r.json() as Promise<T>) : null))
        .then((v) => v && set(v))
        .catch(() => undefined);
    optional<MetersFile>('data/meters.json', setMeters);
    optional<TodayFile>('data/today.json', setToday);
  }, []);

  // Press "/" anywhere to jump to search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(t.tagName)) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const people = load.state === 'ready' ? load.data.people : [];
  const q = query.trim().toLowerCase();
  const shown = q
    ? people.filter((p) => `${p.name} ${p.state ?? ''} ${p.role}`.toLowerCase().includes(q))
    : people;

  return (
    <>
      <header class="site-header">
        <a class="brand" href="#/">Politics Dashboard</a>
        <input
          ref={searchRef}
          class="search"
          type="search"
          placeholder="Search people…  (press / )"
          aria-label="Search people"
          value={query}
          onInput={(e) => setQuery((e.target as HTMLInputElement).value)}
        />
      </header>
      <main class="page">
        {route[0] && route[0] !== 'home' && (
          <p class="note">Page “{route.join('/')}” arrives in a later phase.</p>
        )}
        {load.state === 'loading' && <p class="muted">Loading…</p>}
        {load.state === 'error' && (
          <p class="error">Could not load data/index.json ({load.message}).</p>
        )}
        {load.state === 'ready' && (
          <>
            <h1 class="count">
              {people.length} {people.length === 1 ? 'person' : 'people'} loaded
              {load.data.sample ? ' (sample)' : ''}
            </h1>
            <p class="muted counts">
              {CHAMBERS.map((c, i) => (
                <>
                  {i > 0 && ' · '}
                  <a href={c.source} target="_blank" rel="noopener" title="Source">
                    {people.filter((p) => p.chamber === c.id).length} {c.label}
                  </a>
                </>
              ))}
              {' · '}updated {load.data.generated.slice(0, 10)}
            </p>
            {today && (
              <p class="muted counts">
                Today ({today.date}):{' '}
                {(['house', 'senate'] as const).map((ch, i) => {
                  const c = today.chambers[ch];
                  return (
                    <>
                      {i > 0 && ' · '}
                      <a href={c.source ?? 'data/today.json'} target="_blank" rel="noopener" title={c.note ?? ''}>
                        {ch === 'house' ? 'House' : 'Senate'}{' '}
                        {c.inSession == null ? 'status unknown' : c.inSession ? 'in session' : 'not in session'}
                        {c.votesToday ? `, ${c.votesToday} roll call${c.votesToday === 1 ? '' : 's'}` : ''}
                      </a>
                    </>
                  );
                })}
                {' · '}<span class="dot dot-on" aria-hidden="true" /> = voted today
              </p>
            )}
            {CHAMBERS.map((c) => {
              const rows = shown.filter((p) => p.chamber === c.id);
              if (!rows.length) return null;
              return (
                <section key={c.id}>
                  <h2 class="chamber">
                    {c.label} <span class="muted">({rows.length})</span>
                  </h2>
                  <ul class="people">
                    {rows.map((p) => (
                      <li key={p.id}>
                        <span class={`party party-${(p.party ?? 'x').toLowerCase()}`} title={p.party ?? 'No party'}>
                          {p.party ?? '–'}
                        </span>
                        <span class="name">{p.name}</span>
                        <span class="muted">
                          {p.role}
                          {p.state ? ` · ${p.state}` : ''}
                          {p.district != null ? (p.district === 0 ? ' at-large' : `-${p.district}`) : ''}
                        </span>
                        {p.chamber !== 'executive' && (
                          <MemberStats id={p.id} meters={meters} today={today} />
                        )}
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })}
          </>
        )}
      </main>
    </>
  );
}

const pct = (v: number | null | undefined) => (v == null ? '–' : `${Math.round(v)}%`);

/** Attendance %, party-line % and a "voted today" dot. Each number links to the
 *  member's data file, which holds the explanation, the inputs and source links. */
function MemberStats({ id, meters, today }: { id: string; meters: MetersFile | null; today: TodayFile | null }) {
  const m = meters?.members[id];
  const voted = today?.members[id];
  const detail = `data/people/${id}.json`;
  return (
    <span class="stats">
      {voted != null && (
        <span
          class={`dot ${voted ? 'dot-on' : 'dot-off'}`}
          title={voted ? `Voted today (${today!.date})` : `Missed today's roll calls (${today!.date})`}
          role="img"
          aria-label={voted ? 'Voted today' : 'Did not vote today'}
        />
      )}
      {m && (
        <>
          <a href={detail} target="_blank" rel="noopener" title="Attendance: share of roll-call votes cast. Opens the inputs and sources.">
            <span class="muted">attendance</span> {pct(m.attendance)}
          </a>
          <a href={detail} target="_blank" rel="noopener" title="Party line: share of party-split votes cast with their party. Opens the inputs and sources.">
            <span class="muted">party line</span> {pct(m.partyLine)}
          </a>
        </>
      )}
    </span>
  );
}

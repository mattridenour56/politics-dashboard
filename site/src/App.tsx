import { useEffect, useRef, useState } from 'preact/hooks';
import type { IndexFile } from './types';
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

  useEffect(() => {
    fetch('data/index.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<IndexFile>;
      })
      .then((data) => setLoad({ state: 'ready', data }))
      .catch((e) => setLoad({ state: 'error', message: String(e) }));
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

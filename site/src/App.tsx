import { useEffect, useRef, useState } from 'preact/hooks';
import type { IndexFile } from './types';
import { useRoute } from './router';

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
            {load.data.sample && (
              <p class="note">
                These are made-up sample people so the page has something to show. Real
                members of Congress arrive in Phase 2.
              </p>
            )}
            <ul class="people">
              {shown.map((p) => (
                <li key={p.id}>
                  <span class={`party party-${p.party.toLowerCase()}`} title={p.party}>
                    {p.party}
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
          </>
        )}
      </main>
    </>
  );
}

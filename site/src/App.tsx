import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { REPO, SCORING, SCORING_URL } from './config';
import { CoreContext } from './context';
import { currentCongress, ready, useGroups, useIndex, useMeta, useMeters, useToday } from './data';
import { congressStart, fmtDate, ordinal, seat } from './format';
import { go, memberHref, useRoute } from './router';
import { buildDocs, search, type SearchDoc } from './search';
import { getSettings, setSettings } from './store';
import { PartyTag, Photo } from './components/bits';
import { Home } from './pages/Home';
import { Directory } from './pages/Directory';
import { Member } from './pages/Member';
import { GroupPage, GroupsList } from './pages/Groups';
import { Compare } from './pages/Compare';
import { Executive } from './pages/Executive';
import { Issues } from './pages/Issues';
import { SettingsPage } from './pages/Settings';
import { StatusPage } from './pages/Status';
import { Methods } from './pages/Methods';
import { Fairness } from './pages/Fairness';

// A fresh visit with no route opens the user's chosen landing page.
if (!location.hash || location.hash === '#') {
  const landing = getSettings().landing;
  if (landing && landing !== '#/') history.replaceState(null, '', landing);
}

const NAV = [
  ['', 'Today'], ['directory', 'People'], ['groups', 'Groups'], ['compare', 'Compare'],
  ['issues', 'Issues'], ['executive', 'Executive'], ['methods', 'How it works'], ['settings', 'Settings'],
] as const;
const ABOUT = ['methods', 'fairness', 'status'];

export function App() {
  const route = useRoute();
  const index = useIndex();
  const small = [useMeters(), useToday(), useGroups(), useMeta()] as const;
  const [meters, today, groups, meta] = [ready(small[0]), ready(small[1]), ready(small[2]), ready(small[3])];
  // Wait for all the small shared files, so the page does not jump as each one arrives.
  const settled = small.every((l) => l.state !== 'loading');

  const core = useMemo(() => {
    if (index.state !== 'ready' || !settled) return null;
    const people = index.data.people;
    return {
      index: index.data, byId: new Map(people.map((p) => [p.id, p])),
      meters, today, groups, meta, docs: buildDocs(people, groups),
    };
  }, [index, settled, meters, today, groups, meta]);

  useEffect(() => { window.scrollTo(0, 0); }, [route.join('/')]);

  const page = route[0] ?? '';
  const who = page === 'member' ? core?.byId.get(route[1])?.name : undefined;
  useEffect(() => {
    const name = who ?? (page === 'fairness' ? 'Fairness report' : page === 'status' ? 'Status' : NAV.find(([id]) => id && id === page)?.[1]);
    document.title = name ? `${name} · Politics Dashboard` : 'Politics Dashboard';
  }, [page, who]);
  return (
    <>
      <a class="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus(); }}>Skip to content</a>
      <header class="site-header">
        <a class="brand" href="#/">Politics Dashboard</a>
        <nav aria-label="Main">
          {NAV.map(([id, label]) => (
            <a key={id} href={`#/${id}`} class={page === id || (id === 'groups' && page === 'group') || (id === 'directory' && page === 'member') || (id === 'methods' && ABOUT.includes(page)) ? 'active' : ''}
              aria-current={page === id ? 'page' : undefined}>{label}</a>
          ))}
        </nav>
        <GlobalSearch docs={core?.docs ?? []} />
      </header>
      <main id="main" class="page" tabIndex={-1}>
        {index.state !== 'error' && !core && <p class="muted">Loading…</p>}
        {index.state === 'error' && <p class="error">Could not load data/index.json ({index.message}).</p>}
        {core && (
          <CoreContext.Provider value={core}>
            {core.index.sample && <p class="note">Sample data — not real.</p>}
            {core.index.congress != null && core.index.congress < currentCongress(core) && (
              <p class="note small">The {ordinal(currentCongress(core))} Congress began on {fmtDate(congressStart(currentCongress(core)))}, but the public roster this site reads still lists the {ordinal(core.index.congress)}. New members will appear when it is updated.</p>
            )}
            {page === '' || page === 'home' ? <Home />
              : page === 'directory' ? <Directory viewId={route[1] === 'view' ? route[2] : undefined} />
              : page === 'member' ? <Member id={route[1]} />
              : page === 'groups' ? <GroupsList />
              : page === 'group' ? <GroupPage kind={route[1]} id={route[2]} />
              : page === 'compare' ? <Compare items={(route[1] ?? '').split(',').filter(Boolean)} />
              : page === 'executive' ? <Executive />
              : page === 'issues' ? <Issues id={route[1]} />
              : page === 'methods' ? <Methods />
              : page === 'fairness' ? <Fairness />
              : page === 'status' ? <StatusPage />
              : page === 'settings' ? <SettingsPage />
              : <p class="note">No page called “{route.join('/')}”. <a href="#/">Go to Today</a>.</p>}
          </CoreContext.Provider>
        )}
      </main>
      <footer class="site-footer muted small">
        <p>
          An independent project, not affiliated with or endorsed by the U.S. government, any campaign or any party.
          Scores are judgments made by <a href={SCORING_URL} target="_blank" rel="noopener">published rules</a>. News summaries and promise reviews are written by Claude, an AI model, and can contain mistakes.
        </p>
        <ul class="foot-links">
          <li><a href="#/methods">How it works</a></li>
          <li><a href="#/fairness">Fairness report</a></li>
          <li><a href="#/status">Status</a></li>
          <li><a href={`${REPO}/issues/new`} target="_blank" rel="noopener">Report a mistake</a></li>
          <li><a href={REPO} target="_blank" rel="noopener">Source code and data</a></li>
        </ul>
      </footer>
    </>
  );
}

/** Header search: "/" focuses it; arrows pick; Enter opens; "see all" opens the directory. */
function GlobalSearch({ docs }: { docs: SearchDoc[] }) {
  const [q, setQ] = useState('');
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const results = useMemo(() => (q.trim() ? search(docs, q) : []), [docs, q]);
  const shown = results.slice(0, SCORING.dashboard.search_max_results);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === '/' && !e.ctrlKey && !e.metaKey && !['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) && !t.isContentEditable) {
        e.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
  useEffect(() => setSel(0), [q]);

  const openPerson = (id: string) => { setOpen(false); setQ(''); input.current?.blur(); go(memberHref(id)); };
  const seeAll = () => {
    setSettings((s) => ({ directory: { ...s.directory, q } }));
    setOpen(false); setQ(''); go('#/directory');
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setSel((s) => Math.min(s + 1, shown.length)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
    else if (e.key === 'Enter') {
      e.preventDefault();
      if (sel < shown.length && shown[sel]) openPerson(shown[sel].person.id);
      else if (q.trim()) seeAll();
    } else if (e.key === 'Escape') { setOpen(false); input.current?.blur(); }
  };

  const listId = 'search-results';
  return (
    <div class="gsearch" onFocusOut={(e) => { if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) setOpen(false); }}>
      <input
        ref={input} class="search" type="search" placeholder="Search name, state, committee, caucus…   ( / )"
        aria-label="Search people" role="combobox" list={undefined} aria-expanded={open && !!q.trim()} aria-controls={listId}
        aria-activedescendant={open && shown[sel] ? `sr-${shown[sel].person.id}` : undefined}
        value={q} onInput={(e) => { setQ((e.target as HTMLInputElement).value); setOpen(true); }}
        onFocus={() => setOpen(true)} onKeyDown={onKey}
      />
      {open && q.trim() && (
        <ul class="gsearch-results" id={listId} role="listbox">
          {shown.length === 0 && <li class="muted gs-empty">No one matches “{q}”.</li>}
          {shown.map((d, i) => (
            <li key={d.person.id} id={`sr-${d.person.id}`} role="option" aria-selected={i === sel}
              class={i === sel ? 'sel' : ''} onMouseDown={(e) => { e.preventDefault(); openPerson(d.person.id); }}
              onMouseEnter={() => setSel(i)}>
              <Photo src={d.person.photo} alt="" size={24} />
              <PartyTag party={d.person.party} />
              <span class="gs-name">{d.person.name}</span>
              <span class="muted small">{d.person.chamber === 'executive' ? d.person.role : `${d.person.role} · ${seat(d.person)}`}</span>
            </li>
          ))}
          {results.length > 0 && (
            <li role="option" aria-selected={sel === shown.length} class={`gs-all ${sel === shown.length ? 'sel' : ''}`}
              onMouseDown={(e) => { e.preventDefault(); seeAll(); }} onMouseEnter={() => setSel(shown.length)}>
              See all {results.length} in the directory →
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

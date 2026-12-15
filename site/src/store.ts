import { useEffect, useState } from 'preact/hooks';

/** Everything the dashboard remembers lives in the browser (localStorage). No logins. */

export interface DirectoryView {
  q: string;
  chamber: string[];      // house / senate / executive; empty = all
  party: string[];        // D / R / I; empty = all
  state: string;          // '' = all
  caucus: string;         // '' = all
  committee: string;      // '' = all
  inDC: boolean;          // voted today
  upNext: boolean;        // seat on the ballot next cycle
  watchlist: boolean;     // only pinned people
  sort: { key: string; dir: 1 | -1 };
  columns: string[];
}

export interface SavedView { id: string; name: string; view: DirectoryView }
export interface CustomGroup { id: string; name: string; members: string[] }

export interface Settings {
  version: 1;
  directory: DirectoryView;           // last-used directory state (restored on return)
  savedViews: SavedView[];
  watchlist: string[];
  customGroups: CustomGroup[];
  landing: string;                    // hash route to open on a fresh visit, e.g. "#/directory"
}

export const DEFAULT_COLUMNS = ['state', 'attendance', 'partyLine', 'effectiveness', 'bipartisanship', 'raised', 'small', 'donorSources'];

export const defaultView = (): DirectoryView => ({
  q: '', chamber: [], party: [], state: '', caucus: '', committee: '',
  inDC: false, upNext: false, watchlist: false,
  sort: { key: 'name', dir: 1 }, columns: [...DEFAULT_COLUMNS],
});

const KEY = 'politics-dashboard:settings';

const defaults = (): Settings => ({
  version: 1, directory: defaultView(), savedViews: [], watchlist: [], customGroups: [], landing: '#/',
});

/** Fill in anything missing (older saves, hand-edited imports). */
export function normalize(raw: unknown): Settings {
  const d = defaults();
  if (!raw || typeof raw !== 'object') return d;
  const r = raw as Partial<Settings>;
  const view = (v: unknown): DirectoryView => ({ ...defaultView(), ...(v && typeof v === 'object' ? v : {}) });
  return {
    version: 1,
    directory: view(r.directory),
    savedViews: Array.isArray(r.savedViews)
      ? r.savedViews.filter((s) => s && typeof s.name === 'string').map((s) => ({ id: String(s.id ?? uid()), name: s.name, view: view(s.view) }))
      : [],
    watchlist: Array.isArray(r.watchlist) ? r.watchlist.filter((x) => typeof x === 'string') : [],
    customGroups: Array.isArray(r.customGroups)
      ? r.customGroups.filter((g) => g && typeof g.name === 'string' && Array.isArray(g.members))
          .map((g) => ({ id: String(g.id ?? uid()), name: g.name, members: g.members.filter((x) => typeof x === 'string') }))
      : [],
    landing: typeof r.landing === 'string' && r.landing.startsWith('#/') ? r.landing : '#/',
  };
}

function read(): Settings {
  try {
    return normalize(JSON.parse(localStorage.getItem(KEY) ?? 'null'));
  } catch {
    return defaults();
  }
}

let current = read();
const listeners = new Set<() => void>();

export const getSettings = () => current;

export function setSettings(update: Partial<Settings> | ((s: Settings) => Partial<Settings>)) {
  const patch = typeof update === 'function' ? update(current) : update;
  current = { ...current, ...patch };
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    /* storage full or blocked: settings still work for this visit */
  }
  listeners.forEach((l) => l());
}

export function replaceSettings(s: Settings) {
  setSettings(s);
}

export function useSettings(): Settings {
  const [, force] = useState(0);
  useEffect(() => {
    const l = () => force((n) => n + 1);
    listeners.add(l);
    // Another tab changed them.
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY) { current = read(); l(); }
    };
    window.addEventListener('storage', onStorage);
    return () => { listeners.delete(l); window.removeEventListener('storage', onStorage); };
  }, []);
  return current;
}

export function toggleWatch(id: string) {
  setSettings((s) => ({
    watchlist: s.watchlist.includes(id) ? s.watchlist.filter((x) => x !== id) : [...s.watchlist, id],
  }));
}

export const uid = () => Math.random().toString(36).slice(2, 10);

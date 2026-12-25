import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { STATE_NAMES } from '../config';
import { useCore } from '../context';
import { dataUrl } from '../data';
import { money, PARTY_NAME, seat } from '../format';
import { METER_BY_KEY, METERS } from '../meters';
import { go, groupHref, memberHref } from '../router';
import { search } from '../search';
import { defaultView, getSettings, setSettings, uid, useSettings, type DirectoryView } from '../store';
import { MeterBar } from '../components/Meter';
import { PartyTag, Photo, PinButton } from '../components/bits';
import { Popover } from '../components/Popover';
import type { IndexPerson, MeterKey } from '../types';

interface Col { key: string; label: string; meter?: MeterKey; num?: boolean }

const COLUMNS: Col[] = [
  { key: 'role', label: 'Role' },
  { key: 'state', label: 'State / district' },
  { key: 'party', label: 'Party' },
  { key: 'today', label: 'Voted today' },
  ...METERS.map((m) => ({ key: m.key, label: m.label, meter: m.key, num: true })),
  { key: 'raised', label: 'Raised (this cycle)', num: true },
  { key: 'small', label: 'Small-dollar %', num: true },
  { key: 'home', label: 'Home-state %', num: true },
  { key: 'pac', label: 'PAC %', num: true },
  { key: 'committees', label: 'Committees', num: true },
  { key: 'caucuses', label: 'Caucuses' },
];
const COL = Object.fromEntries(COLUMNS.map((c) => [c.key, c]));

const CHAMBER_LABEL: Record<string, string> = { senate: 'Senate', house: 'House', executive: 'Executive' };

/** Every House seat (and delegate seat) is on the ballot every two years. Senators need their
 *  class, which index.json does not carry yet, so they can't be placed in a cycle here. */
/** Rows drawn at first and added each time the end of the list comes near: 560 rows with photos at once is slow on phones. */
const ROWS = 60;

const upNext = (p: IndexPerson) => p.chamber === 'house';

export function Directory({ viewId }: { viewId?: string }) {
  useEffect(() => {
    if (viewId) { applySavedView(viewId); history.replaceState(null, '', '#/directory'); }
  }, [viewId]);
  const { index, meters, today, groups } = useCore();
  const settings = useSettings();
  const v = settings.directory;
  const set = (patch: Partial<DirectoryView>) => setSettings((s) => ({ directory: { ...s.directory, ...patch } }));
  const [selected, setSelected] = useState<string[]>([]);
  const docs = useCore().docs;

  const committeeOf = useMemo(() => {
    const m = new Map<string, string[]>();
    for (const c of groups?.committees ?? []) for (const id of c.members) m.set(id, [...(m.get(id) ?? []), c.id]);
    return m;
  }, [groups]);
  const caucusName = useMemo(() => new Map((groups?.caucuses ?? []).map((c) => [c.id, c.name])), [groups]);

  const states = useMemo(() => [...new Set(index.people.map((p) => p.state).filter((s): s is string => !!s))].sort(), [index]);

  const value = (p: IndexPerson, key: string): string | number | null => {
    const col = COL[key];
    if (col?.meter) return meters?.members[p.id]?.[col.meter] ?? null;
    switch (key) {
      case 'name': return p.name.split(' ').slice(-1)[0] + ' ' + p.name;
      case 'role': return p.role;
      case 'state': return p.state ? `${p.state}${String(p.district ?? '').padStart(2, '0')}` : null;
      case 'party': return p.party;
      case 'today': return today?.members[p.id] == null ? null : today.members[p.id] ? 1 : 0;
      case 'committees': return p.chamber === 'executive' ? null : (committeeOf.get(p.id)?.length ?? 0);
      case 'raised': case 'small': case 'home': case 'pac': return p.money?.[key] ?? null;
      case 'caucuses': return p.caucuses.length ? p.caucuses.map((c) => caucusName.get(c) ?? c).join(', ') : null;
    }
    return null;
  };

  const rows = useMemo(() => {
    let list = v.q.trim() ? search(docs, v.q).map((d) => d.person) : index.people;
    list = list.filter((p) =>
      (!v.chamber.length || v.chamber.includes(p.chamber)) &&
      (!v.party.length || (p.party != null && v.party.includes(p.party))) &&
      (!v.state || p.state === v.state) &&
      (!v.caucus || p.caucuses.includes(v.caucus)) &&
      (!v.committee || (committeeOf.get(p.id) ?? []).includes(v.committee)) &&
      (!v.inDC || today?.members[p.id] === true) &&
      (!v.upNext || upNext(p)) &&
      (!v.watchlist || settings.watchlist.includes(p.id)));
    // With a search, keep best match first unless the user chose a sort.
    if (v.q.trim() && v.sort.key === 'name') return list;
    const k = v.sort.key, dir = v.sort.dir;
    return [...list].sort((a, b) => {
      const x = value(a, k), y = value(b, k);
      if (x == null && y == null) return 0;
      if (x == null) return 1;            // missing data always last
      if (y == null) return -1;
      return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * dir;
    });
  }, [v, index, docs, meters, today, committeeOf, settings.watchlist]);

  const [limit, setLimit] = useState(ROWS);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => setLimit(ROWS), [v]);
  useEffect(() => {
    if (!end.current || limit >= rows.length) return;
    const io = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) setLimit((n) => n + ROWS); }, { rootMargin: '600px' });
    io.observe(end.current);
    return () => io.disconnect();
  }, [limit, rows.length]);

  const sortBy = (key: string) => set({ sort: { key, dir: v.sort.key === key ? (v.sort.dir === 1 ? -1 : 1) : COL[key]?.num ? -1 : 1 } });
  const toggle = (list: string[], x: string) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);
  const activeFilters = v.chamber.length + v.party.length + (v.state ? 1 : 0) + (v.caucus ? 1 : 0) + (v.committee ? 1 : 0) + (v.inDC ? 1 : 0) + (v.upNext ? 1 : 0) + (v.watchlist ? 1 : 0) + (v.q ? 1 : 0);

  const allShownSelected = rows.length > 0 && rows.every((p) => selected.includes(p.id));

  return (
    <>
      <h1>People <span class="muted h-sub">{rows.length} of {index.people.length}</span></h1>

      <div class="toolbar" role="search">
        <input type="search" class="search small-search" placeholder="Filter by name, state, committee, caucus…" aria-label="Filter the directory"
          value={v.q} onInput={(e) => set({ q: (e.target as HTMLInputElement).value })} />
        <fieldset class="seg"><legend class="sr">Chamber</legend>
          {(['senate', 'house', 'executive'] as const).map((c) => (
            <button type="button" key={c} aria-pressed={v.chamber.includes(c)} onClick={() => set({ chamber: toggle(v.chamber, c) })}>{CHAMBER_LABEL[c]}</button>
          ))}
        </fieldset>
        <fieldset class="seg"><legend class="sr">Party</legend>
          {['D', 'R', 'I'].map((p) => (
            <button type="button" key={p} aria-pressed={v.party.includes(p)} onClick={() => set({ party: toggle(v.party, p) })}>
              <span class={`pdot party-${p.toLowerCase()}`} aria-hidden="true" />{PARTY_NAME[p]}
            </button>
          ))}
        </fieldset>
        <select aria-label="State" value={v.state} onChange={(e) => set({ state: (e.target as HTMLSelectElement).value })}>
          <option value="">All states</option>
          {states.map((s) => <option key={s} value={s}>{STATE_NAMES[s] ?? s}</option>)}
        </select>
        <select aria-label="Caucus" value={v.caucus} onChange={(e) => set({ caucus: (e.target as HTMLSelectElement).value })}>
          <option value="">Any caucus</option>
          {(groups?.caucuses ?? []).filter((c) => c.members.length).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select aria-label="Committee" value={v.committee} onChange={(e) => set({ committee: (e.target as HTMLSelectElement).value })} class="wide-select">
          <option value="">Any committee</option>
          {(groups?.committees ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label class="check"><input type="checkbox" checked={v.inDC} onChange={() => set({ inDC: !v.inDC })} /> In DC today</label>
        <label class="check" title="Every House seat is elected every two years. Senators are not marked yet (Senate class is not in the index)."><input type="checkbox" checked={v.upNext} onChange={() => set({ upNext: !v.upNext })} /> Up next cycle</label>
        <label class="check"><input type="checkbox" checked={v.watchlist} onChange={() => set({ watchlist: !v.watchlist })} /> ★ My watchlist</label>
        {activeFilters > 0 && <button type="button" class="link" onClick={() => set({ ...defaultView(), columns: v.columns, sort: v.sort })}>Clear filters</button>}
      </div>

      <div class="toolbar toolbar-2">
        <Popover label="Choose columns" trigger={<>Columns ▾</>} class="btn-pop">
          <p class="pop-title">Show these columns</p>
          {COLUMNS.map((c) => (
            <label class="check block" key={c.key}>
              <input type="checkbox" checked={v.columns.includes(c.key)} onChange={() => set({ columns: COLUMNS.map((x) => x.key).filter((k) => (k === c.key ? !v.columns.includes(k) : v.columns.includes(k))) })} />
              {c.label}{c.meter && METER_BY_KEY[c.meter].pending ? <span class="muted small"> (no data yet)</span> : null}
            </label>
          ))}
        </Popover>
        <label class="inline">Sort by{' '}
          <select value={v.sort.key} onChange={(e) => set({ sort: { key: (e.target as HTMLSelectElement).value, dir: COL[(e.target as HTMLSelectElement).value]?.num ? -1 : 1 } })}>
            <option value="name">Name</option>
            {COLUMNS.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </label>
        <button type="button" class="btn" onClick={() => set({ sort: { ...v.sort, dir: v.sort.dir === 1 ? -1 : 1 } })} title="Switch the sort direction">
          {v.sort.dir === 1 ? '↑ A→Z / low→high' : '↓ Z→A / high→low'}
        </button>
        <SavedViews />
        {v.upNext && <span class="muted small">“Up next cycle” covers the House only: Senate class isn’t in the data yet.</span>}
      </div>

      {selected.length > 0 && <SelectionBar selected={selected} clear={() => setSelected([])} />}

      <div class="table-wrap">
        <table class="dir">
          <thead>
            <tr>
              <th class="c-sel"><input type="checkbox" aria-label="Select all shown" checked={allShownSelected}
                onChange={() => setSelected(allShownSelected ? selected.filter((id) => !rows.some((p) => p.id === id)) : [...new Set([...selected, ...rows.map((p) => p.id)])])} /></th>
              <th class="c-pin"><span class="sr">Watchlist</span></th>
              <SortTh k="name" label="Name" v={v} onSort={sortBy} />
              {v.columns.map((k) => COL[k] && <SortTh key={k} k={k} label={COL[k].meter ? METER_BY_KEY[COL[k].meter!].short : COL[k].label} title={COL[k].meter ? METER_BY_KEY[COL[k].meter!].about : undefined} v={v} onSort={sortBy} num={COL[k].num} />)}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((p) => (
              <tr key={p.id}>
                <td class="c-sel"><input type="checkbox" aria-label={`Select ${p.name}`} checked={selected.includes(p.id)} onChange={() => setSelected(toggle(selected, p.id))} /></td>
                <td class="c-pin"><PinButton id={p.id} name={p.name} /></td>
                <td class="c-name">
                  <a href={memberHref(p.id)}><Photo src={p.photo} alt="" size={22} /><PartyTag party={p.party} /> {p.name}</a>
                </td>
                {v.columns.map((k) => COL[k] && <Cell key={k} p={p} k={k} raw={value(p, k)} />)}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p class="muted pad">No one matches these filters.</p>}
      </div>
      <div ref={end}>
        {limit < rows.length && <button type="button" class="btn" onClick={() => setLimit(rows.length)}>Show all {rows.length}</button>}
      </div>
      <p class="muted small">Scores: <a href={dataUrl('meters.json')} target="_blank" rel="noopener">meters.json</a> · People and money summaries: <a href={dataUrl('index.json')} target="_blank" rel="noopener">index.json</a> (money from the <a href="https://www.fec.gov/data/" target="_blank" rel="noopener">FEC</a>, current two-year cycle; percentages are of money given directly to the campaign). Open a person to see why each score is what it is.</p>
    </>
  );
}

function SortTh({ k, label, v, onSort, num, title }: { k: string; label: string; v: DirectoryView; onSort: (k: string) => void; num?: boolean; title?: string }) {
  const on = v.sort.key === k;
  return (
    <th class={num ? 'num' : ''} aria-sort={on ? (v.sort.dir === 1 ? 'ascending' : 'descending') : undefined} title={title}>
      <button type="button" class="th-btn" onClick={() => onSort(k)}>{label}{on ? (v.sort.dir === 1 ? ' ↑' : ' ↓') : ''}</button>
    </th>
  );
}

function Cell({ p, k, raw }: { p: IndexPerson; k: string; raw: string | number | null }) {
  const col = COL[k];
  if (col.meter) {
    if (p.chamber === 'executive') return <td class="num muted">—</td>;
    const def = METER_BY_KEY[col.meter];
    return (
      <td class="num">
        {raw == null
          ? <span class="muted small" title={def.pending ?? 'Not enough data to score'}>{def.pending ? 'no data yet' : 'not enough data'}</span>
          : <a href={`${memberHref(p.id)}`} title={`${def.label}: ${Math.round(raw as number)}. Open the member page to see why.`}><MeterBar score={raw as number} neutral={def.neutral} size="sm" /></a>}
      </td>
    );
  }
  switch (k) {
    case 'state': return <td>{p.state ? <a href={groupHref('state', p.state)}>{seat(p)}</a> : '—'}</td>;
    case 'party': return <td>{p.party ? <a href={groupHref('party', p.party)}>{PARTY_NAME[p.party]}</a> : '—'}</td>;
    case 'today': return <td>{raw == null ? <span class="muted small">no votes</span> : raw ? <a href={dataUrl('today.json')} target="_blank" rel="noopener"><span class="dot dot-on" aria-hidden="true" /> voted</a> : <a href={dataUrl('today.json')} target="_blank" rel="noopener"><span class="dot dot-off" aria-hidden="true" /> missed</a>}</td>;
    case 'caucuses': return <td class="small">{raw ?? <span class="muted">—</span>}</td>;
    case 'committees': return <td class="num">{raw ?? '—'}</td>;
    case 'raised': case 'small': case 'home': case 'pac':
      if (p.chamber === 'executive') return <td class="num muted">—</td>;
      if (raw == null) return <td class="num"><span class="muted small" title={p.money === undefined ? 'Money data not fetched yet' : 'No FEC totals found; see the member page'}>—</span></td>;
      return (
        <td class="num">
          <a href={memberHref(p.id)} title={`FEC, ${p.money?.cycle} cycle. Open the member page for details and FEC links.`}>
            {k === 'raised' ? money(raw as number) : `${Math.round(raw as number)}%`}
          </a>
        </td>
      );
    default: return <td class="small">{raw ?? '—'}</td>;
  }
}

function SavedViews() {
  const settings = useSettings();
  const [name, setName] = useState('');
  const save = () => {
    const n = name.trim() || `View ${settings.savedViews.length + 1}`;
    setSettings((s) => ({ savedViews: [...s.savedViews.filter((x) => x.name !== n), { id: uid(), name: n, view: { ...s.directory } }] }));
    setName('');
  };
  return (
    <Popover label="Saved views" trigger={<>Saved views ({settings.savedViews.length}) ▾</>} class="btn-pop">
      <p class="pop-title">Saved views</p>
      {settings.savedViews.length === 0 && <p class="muted small">None yet. Set filters, sort and columns, then save them here.</p>}
      <ul class="plain">
        {settings.savedViews.map((sv) => (
          <li key={sv.id} class="sv-row">
            <button type="button" class="link" onClick={() => setSettings({ directory: { ...sv.view } })}>{sv.name}</button>
            <button type="button" class="link muted small" onClick={() => setSettings({ landing: `#/directory/view/${sv.id}` })} title="Open this view when the site first loads">make landing page</button>
            <button type="button" class="link danger small" aria-label={`Delete view ${sv.name}`} onClick={() => setSettings((s) => ({ savedViews: s.savedViews.filter((x) => x.id !== sv.id) }))}>delete</button>
          </li>
        ))}
      </ul>
      <form class="row" onSubmit={(e) => { e.preventDefault(); save(); }}>
        <input aria-label="Name for this view" placeholder="Name this view" value={name} onInput={(e) => setName((e.target as HTMLInputElement).value)} />
        <button class="btn primary" type="submit">Save current view</button>
      </form>
    </Popover>
  );
}

function SelectionBar({ selected, clear }: { selected: string[]; clear: () => void }) {
  const [name, setName] = useState('');
  const make = () => {
    const id = uid();
    setSettings((s) => ({ customGroups: [...s.customGroups, { id, name: name.trim() || `My group ${s.customGroups.length + 1}`, members: selected }] }));
    clear();
    go(groupHref('custom', id));
  };
  return (
    <div class="selbar" role="region" aria-label="Selected people">
      <strong>{selected.length} selected</strong>
      <form class="row" onSubmit={(e) => { e.preventDefault(); make(); }}>
        <input aria-label="Name for the new group" placeholder="Group name" value={name} onInput={(e) => setName((e.target as HTMLInputElement).value)} />
        <button class="btn primary" type="submit">Create custom group</button>
      </form>
      {selected.length >= 2 && selected.length <= 4 && <a class="btn" href={`#/compare/${selected.join(',')}`}>Compare these {selected.length}</a>}
      <button type="button" class="btn" onClick={() => { setSettings((s) => ({ watchlist: [...new Set([...s.watchlist, ...selected])] })); }}>★ Add to watchlist</button>
      <button type="button" class="link" onClick={clear}>Clear selection</button>
    </div>
  );
}

/** Apply a saved view by id (used by a landing page like #/directory/view/abc). */
export function applySavedView(id: string) {
  const sv = getSettings().savedViews.find((x) => x.id === id);
  if (sv) setSettings({ directory: { ...sv.view } });
}

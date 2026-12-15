import { useState } from 'preact/hooks';
import { useCore } from '../context';
import { groupHref, memberHref } from '../router';
import { getSettings, normalize, replaceSettings, setSettings, useSettings } from '../store';
import { PinButton } from '../components/bits';

const LANDINGS: [string, string][] = [
  ['#/', 'Today'], ['#/directory', 'People directory'], ['#/groups', 'Groups'], ['#/executive', 'President and cabinet'],
];

export function SettingsPage() {
  const s = useSettings();
  const { byId } = useCore();
  const [msg, setMsg] = useState<string | null>(null);

  const exportFile = () => {
    const blob = new Blob([JSON.stringify({ app: 'politics-dashboard', exported: new Date().toISOString(), settings: getSettings() }, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `politics-dashboard-settings-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const importFile = async (f: File | undefined) => {
    if (!f) return;
    try {
      const raw = JSON.parse(await f.text());
      const next = normalize(raw.settings ?? raw);
      if (!confirm(`Replace your current settings with this file? It has ${next.savedViews.length} saved views, ${next.watchlist.length} watchlist people and ${next.customGroups.length} groups.`)) return;
      replaceSettings(next);
      setMsg('Settings imported.');
    } catch (e) {
      setMsg(`That file could not be read as settings (${e instanceof Error ? e.message : e}).`);
    }
  };

  const landingOptions = [...LANDINGS, ...s.savedViews.map((v) => [`#/directory/view/${v.id}`, `Saved view: ${v.name}`] as [string, string]),
    ...s.customGroups.map((g) => [groupHref('custom', g.id), `My group: ${g.name}`] as [string, string])];

  return (
    <>
      <h1>My settings</h1>
      <p class="muted">Everything here is stored only in this browser. Use Export / Import to move it to another computer.</p>

      <section class="card">
        <h2>Landing page</h2>
        <label>Open this page when I visit the site:{' '}
          <select value={s.landing} onChange={(e) => setSettings({ landing: (e.target as HTMLSelectElement).value })}>
            {landingOptions.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
      </section>

      <section class="card">
        <h2>My watchlist ({s.watchlist.length})</h2>
        {s.watchlist.length === 0 ? <p class="muted">Click ☆ next to anyone to pin them here.</p> : (
          <ul class="plain">{s.watchlist.map((id) => <li key={id}><PinButton id={id} name={byId.get(id)?.name ?? id} /> <a href={memberHref(id)}>{byId.get(id)?.name ?? `${id} (no longer listed)`}</a></li>)}</ul>
        )}
      </section>

      <section class="card">
        <h2>Saved views ({s.savedViews.length})</h2>
        {s.savedViews.length === 0 ? <p class="muted">Save a directory view from the “Saved views” menu on the People page.</p> : (
          <ul class="plain">{s.savedViews.map((v) => (
            <li key={v.id}><a href={`#/directory/view/${v.id}`}>{v.name}</a>{' '}
              <button type="button" class="link danger small" onClick={() => setSettings((x) => ({ savedViews: x.savedViews.filter((y) => y.id !== v.id) }))}>delete</button></li>
          ))}</ul>
        )}
      </section>

      <section class="card">
        <h2>My groups ({s.customGroups.length})</h2>
        {s.customGroups.length === 0 ? <p class="muted">Tick people in the directory and choose “Create custom group”.</p> : (
          <ul class="plain">{s.customGroups.map((g) => <li key={g.id}><a href={groupHref('custom', g.id)}>{g.name}</a> <span class="muted">{g.members.length} people</span></li>)}</ul>
        )}
      </section>

      <section class="card">
        <h2>Export / Import</h2>
        <p class="row">
          <button type="button" class="btn primary" onClick={exportFile}>Export settings file</button>
          <label class="btn">Import settings file…<input type="file" accept="application/json,.json" class="sr" onChange={(e) => importFile((e.target as HTMLInputElement).files?.[0])} /></label>
          <button type="button" class="btn danger" onClick={() => { if (confirm('Reset all settings in this browser?')) { localStorage.removeItem('politics-dashboard:settings'); location.reload(); } }}>Reset everything</button>
        </p>
        {msg && <p class="note" role="status">{msg}</p>}
      </section>
    </>
  );
}

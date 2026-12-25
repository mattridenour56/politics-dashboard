import { useMemo, useState } from 'preact/hooks';
import { SCORING } from '../config';
import { useCore } from '../context';
import { currentCongress, dataUrl, ready, useMajorBills, useVotes } from '../data';
import { fmtDate, ordinal, seat } from '../format';
import { groupAverage, KIND_LABEL, resolveGroup, type GroupKind } from '../groups';
import { METERS } from '../meters';
import { go, groupHref, memberHref } from '../router';
import { search } from '../search';
import { useSettings } from '../store';
import { isFinalPassage, position, POSITION_TEXT } from '../votes';
import { PartyTag, Photo } from '../components/bits';
import { Meter } from '../components/Meter';
import type { RollCall, VotesFile } from '../types';

const MAX = 4;

interface Item { key: string; label: string; href: string; members: string[]; personId?: string; sub: string }

export function Compare({ items }: { items: string[] }) {
  const core = useCore();
  const settings = useSettings();
  const resolved: Item[] = items.slice(0, MAX).map((k) => {
    if (k.includes(':')) {
      const [kind, id] = k.split(':');
      const g = resolveGroup(core, settings, kind, id);
      return g ? { key: k, label: g.name, href: groupHref(kind, id), members: g.members, sub: `${KIND_LABEL[kind as GroupKind]} · ${g.members.length} members` } : null;
    }
    const p = core.byId.get(k);
    return p ? { key: k, label: p.name, href: memberHref(k), members: [k], personId: k, sub: `${p.party ?? ''} · ${p.role}${p.state ? ` · ${seat(p)}` : ''}` } : null;
  }).filter((x): x is Item => !!x);

  const setItems = (keys: string[]) => go(`#/compare/${keys.join(',')}`);
  const chambers = useMemo(() => {
    const s = new Set<'house' | 'senate'>();
    for (const it of resolved) for (const m of it.members) {
      const c = core.byId.get(m)?.chamber;
      if (c === 'house' || c === 'senate') s.add(c);
    }
    return [...s];
  }, [resolved.map((r) => r.key).join(',')]);
  const votes = useVotes(resolved.length ? chambers : null, [currentCongress(core)]);
  const major = useMajorBills(resolved.length > 0);

  const keyVotes = useMemo(() => {
    const v = ready(votes), mb = ready(major);
    if (!v || !mb) return null;
    const byId = new Map<string, { roll: RollCall; file: VotesFile }>();
    for (const f of v) for (const r of f.votes) byId.set(r.id, { roll: r, file: f });
    const out: { label: string; title: string; url: string; roll: RollCall; file: VotesFile }[] = [];
    for (const b of mb.bills) {
      const fv = b.floorVotes.filter((x) => byId.has(x.id));
      const pick = fv.filter((x) => isFinalPassage(x.question)).pop() ?? null;
      if (!pick) continue;
      const hit = byId.get(pick.id)!;
      out.push({ label: b.label, title: b.title, url: b.url, ...hit });
    }
    return out.sort((a, b) => (b.roll.date + b.roll.id).localeCompare(a.roll.date + a.roll.id)).slice(0, SCORING.dashboard.compare_key_votes_n);
  }, [votes, major]);

  return (
    <>
      <h1>Compare</h1>
      <p class="muted">Pick 2 to {MAX} people or groups. {resolved.length >= MAX && 'Remove one to add another.'}</p>
      {resolved.length < MAX && <Picker existing={resolved.map((r) => r.key)} add={(k) => setItems([...resolved.map((r) => r.key), k])} />}

      {resolved.length > 0 && (
        <div class="compare-wrap">
          <table class="compare">
            <thead>
              <tr>
                <th scope="col"><span class="sr">Measure</span></th>
                {resolved.map((it) => (
                  <th scope="col" key={it.key}>
                    <div class="cmp-head">
                      {it.personId && <Photo src={core.byId.get(it.personId)!.photo} alt="" size={36} />}
                      <div>
                        <a href={it.href}>{it.personId && <PartyTag party={core.byId.get(it.personId)!.party} />} {it.label}</a>
                        <div class="muted small">{it.sub}</div>
                        <button type="button" class="link small" onClick={() => setItems(resolved.filter((r) => r.key !== it.key).map((r) => r.key))} aria-label={`Remove ${it.label}`}>remove</button>
                      </div>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {METERS.map((m) => (
                <tr key={m.key}>
                  <th scope="row">{m.label}</th>
                  {resolved.map((it) => {
                    const a = it.personId
                      ? { avg: core.meters?.members[it.personId]?.[m.key] ?? null, values: [], of: 1 }
                      : groupAverage(core, it.members, m.key);
                    return (
                      <td key={it.key}>
                        <Meter def={m} score={a.avg}
                          sources={[it.personId ? { label: 'full explanation on their page', href: it.href } : { label: 'meters.json', href: dataUrl('meters.json') }]}
                          extra={!it.personId ? <p>Average of the {a.values.length} of {a.of} members with a score.</p> : undefined} />
                      </td>
                    );
                  })}
                </tr>
              ))}
              <tr class="section-row"><th colSpan={resolved.length + 1}>Key votes <span class="muted small">— latest passage votes on major bills</span></th></tr>
              {(votes.state === 'loading' || major.state === 'loading') && <tr><td colSpan={resolved.length + 1} class="muted">Loading votes…</td></tr>}
              {keyVotes?.length === 0 && <tr><td colSpan={resolved.length + 1} class="muted">No passage votes on major bills yet in the {ordinal(currentCongress(core))} Congress.</td></tr>}
              {keyVotes?.map((kv) => (
                <tr key={kv.roll.id}>
                  <th scope="row" class="kv">
                    <a href={kv.url} target="_blank" rel="noopener">{kv.label}</a> <span class="small">{kv.title.length > 80 ? kv.title.slice(0, 77) + '…' : kv.title}</span>
                    <div class="muted small">{fmtDate(kv.roll.date)} · {kv.roll.question} · <a href={kv.roll.source} target="_blank" rel="noopener">{kv.roll.result}</a></div>
                  </th>
                  {resolved.map((it) => <td key={it.key}><KeyVoteCell members={it.members} file={kv.file} roll={kv.roll} single={!!it.personId} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function KeyVoteCell({ members, file, roll, single }: { members: string[]; file: VotesFile; roll: RollCall; single: boolean }) {
  const codes = members.map((m) => position(file, roll, m)).filter((c) => c !== '.');
  if (!codes.length) return <span class="muted small">not in this chamber</span>;
  if (single) return <a href={roll.source} target="_blank" rel="noopener" class={`pos pos-${codes[0]}`}>{POSITION_TEXT[codes[0]]}</a>;
  const y = codes.filter((c) => c === 'Y').length, n = codes.filter((c) => c === 'N').length, other = codes.length - y - n;
  return (
    <a href={roll.source} target="_blank" rel="noopener" title={`${y} yea, ${n} nay, ${other} other/not voting`}>
      <span class="pos pos-Y">{y} yea</span> · <span class="pos pos-N">{n} nay</span>{other > 0 && <span class="muted small"> · {other} other</span>}
    </a>
  );
}

function Picker({ existing, add }: { existing: string[]; add: (k: string) => void }) {
  const core = useCore();
  const settings = useSettings();
  const [q, setQ] = useState('');
  const results = q.trim() ? search(core.docs, q).filter((d) => !existing.includes(d.person.id)).slice(0, SCORING.dashboard.search_max_results) : [];
  const groups = core.groups;
  return (
    <div class="toolbar picker">
      <div class="gsearch">
        <input type="search" placeholder="Add a person…" aria-label="Add a person to compare" value={q} onInput={(e) => setQ((e.target as HTMLInputElement).value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && results[0]) { add(results[0].person.id); setQ(''); } }} />
        {results.length > 0 && (
          <ul class="gsearch-results">
            {results.map((d) => <li key={d.person.id}><button type="button" class="link" onClick={() => { add(d.person.id); setQ(''); }}><PartyTag party={d.person.party} /> {d.person.name} <span class="muted small">{seat(d.person)}</span></button></li>)}
          </ul>
        )}
      </div>
      <select aria-label="Add a group" value="" onChange={(e) => { const v = (e.target as HTMLSelectElement).value; if (v) add(v); }}>
        <option value="">Add a group…</option>
        {groups && <optgroup label="Parties">{groups.parties.map((p) => <option key={p.id} value={`party:${p.id}`}>{p.name}</option>)}</optgroup>}
        {settings.customGroups.length > 0 && <optgroup label="My groups">{settings.customGroups.map((g) => <option key={g.id} value={`custom:${g.id}`}>{g.name}</option>)}</optgroup>}
        {groups && <optgroup label="Caucuses">{groups.caucuses.filter((c) => c.members.length).map((c) => <option key={c.id} value={`caucus:${c.id}`}>{c.name}</option>)}</optgroup>}
        {groups && <optgroup label="State delegations">{groups.states.map((s) => <option key={s.id} value={`state:${s.id}`}>{s.name}</option>)}</optgroup>}
        {groups && <optgroup label="Committees">{groups.committees.map((c) => <option key={c.id} value={`committee:${c.id}`}>{c.name}</option>)}</optgroup>}
      </select>
    </div>
  );
}

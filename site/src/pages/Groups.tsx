import { useMemo, useState } from 'preact/hooks';
import { useCore } from '../context';
import { congressesSince, currentCongress, dataUrl, ready, useVotes, votesPath } from '../data';
import { congressStart, fmtDate, ordinal, seat } from '../format';
import { groupAverage, groupKey, KIND_LABEL, resolveGroup, type GroupKind } from '../groups';
import { METERS } from '../meters';
import { go, groupHref, memberHref } from '../router';
import { setSettings, useSettings } from '../store';
import { cohesion, cohesionSince } from '../votes';
import { DotStrip, Ext, PartyTag, Photo, PinButton } from '../components/bits';
import { Meter, MeterBar } from '../components/Meter';
import { Popover } from '../components/Popover';

export function GroupsList() {
  const { groups, index } = useCore();
  const settings = useSettings();
  if (!groups) return <p class="muted">Loading groups…</p>;
  const count = (ids: string[]) => ids.length;
  return (
    <>
      <h1>Groups</h1>
      <p class="muted">Parties, caucuses, state delegations, committees and your own groups. Make your own by ticking people in the <a href="#/directory">directory</a>.</p>
      <div class="grid2">
        <section class="card">
          <h2>Parties</h2>
          <ul class="plain">{groups.parties.map((p) => <li key={p.id}><a href={groupHref('party', p.id)}><PartyTag party={p.id} /> {p.name}</a> <span class="muted">{count(p.members)}</span></li>)}</ul>
          <h2>My groups</h2>
          {settings.customGroups.length === 0 ? <p class="muted small">None yet.</p> : (
            <ul class="plain">{settings.customGroups.map((g) => <li key={g.id}><a href={groupHref('custom', g.id)}>{g.name}</a> <span class="muted">{g.members.length}</span></li>)}</ul>
          )}
        </section>
        <section class="card">
          <h2>Caucuses</h2>
          {(['ideological', 'issue'] as const).map((k) => (
            <div key={k}>
              <h3 class="small muted">{k === 'ideological' ? 'Ideological' : 'Issue'}</h3>
              <ul class="plain">{groups.caucuses.filter((c) => c.kind === k).map((c) => (
                <li key={c.id}><a href={groupHref('caucus', c.id)}>{c.name}</a> <span class="muted">{c.members.length || 'no roster yet'}</span></li>
              ))}</ul>
            </div>
          ))}
          <p class="small"><a href={groups.sources?.caucuses} target="_blank" rel="noopener">Caucus rosters source</a></p>
        </section>
      </div>
      <div class="grid2">
        <section class="card">
          <h2>State delegations</h2>
          <ul class="cols4">{groups.states.map((s) => <li key={s.id}><a href={groupHref('state', s.id)}>{s.name}</a> <span class="muted small">{s.senate.length + s.house.length}</span></li>)}</ul>
        </section>
        <section class="card">
          <h2>Committees</h2>
          {(['house', 'senate', 'joint'] as const).map((ch) => (
            <div key={ch}>
              <h3 class="small muted">{ch[0].toUpperCase() + ch.slice(1)}</h3>
              <ul class="plain">{groups.committees.filter((c) => c.chamber === ch).map((c) => (
                <li key={c.id}><a href={groupHref('committee', c.id)}>{c.name.replace(/^(House|Senate|Joint) Committee on /, '')}</a> <span class="muted small">{c.members.length}</span></li>
              ))}</ul>
            </div>
          ))}
        </section>
      </div>
      <p class="muted small">From <a href={dataUrl('groups.json')} target="_blank" rel="noopener">groups.json</a>, generated {fmtDate(groups.generated)}. {index.people.length} people in total.</p>
    </>
  );
}

export function GroupPage({ kind, id }: { kind?: string; id?: string }) {
  const core = useCore();
  const settings = useSettings();
  const g = kind && id ? resolveGroup(core, settings, kind, id) : null;
  const chambers = useMemo(() => {
    if (!g) return null;
    const set = new Set(g.members.map((m) => core.byId.get(m)?.chamber).filter((c): c is 'house' | 'senate' => c === 'house' || c === 'senate'));
    return [...set];
  }, [g?.members.join(',')]);
  const votes = useVotes(chambers, congressesSince(core, cohesionSince()));
  const coh = useMemo(() => {
    const v = ready(votes);
    return v && g ? cohesion(v, g.members) : null;
  }, [votes, g?.members.join(',')]);

  if (!core.groups && kind !== 'custom') return <p class="muted">Loading groups…</p>;
  if (!g) return <p class="note">Group not found. <a href="#/groups">See all groups</a>.</p>;

  const members = g.members.map((m) => core.byId.get(m)!).sort((a, b) => a.name.split(' ').pop()!.localeCompare(b.name.split(' ').pop()!));
  const partyCounts = members.reduce<Record<string, number>>((a, p) => ({ ...a, [p.party ?? '–']: (a[p.party ?? '–'] ?? 0) + 1 }), {});
  const congress = currentCongress(core);
  const early = Date.now() - Date.parse(congressStart(congress)) < 60 * 86400e3;
  const leaderTitle = new Map((g.leaders ?? []).map((l) => [l.id, l.title]));

  return (
    <>
      <p class="crumbs muted small"><a href="#/groups">Groups</a> › {KIND_LABEL[g.kind as GroupKind]}</p>
      <h1>{g.name} <span class="muted h-sub">{members.length} members</span></h1>
      <p class="muted">
        {Object.entries(partyCounts).map(([p, n], i) => <>{i > 0 && ' · '}<PartyTag party={p === '–' ? null : p} /> {n}</>)}
        {g.note && <> · {g.note}</>}
        {g.source && <> · <Ext href={g.source}>source</Ext></>}
      </p>
      <p class="row">
        <a class="btn" href={`#/compare/${groupKey(g.kind, g.id)}`}>Compare with…</a>
        {g.kind === 'custom' && <CustomGroupTools id={g.id} name={g.name} />}
      </p>
      {g.kind === 'committee' && early && (
        <p class="note small">Committee seats are handed out again in each Congress. The {ordinal(congress)} Congress began on {fmtDate(congressStart(congress))}, so this list may be empty or out of date for a few weeks.</p>
      )}
      {g.kind === 'caucus' && g.asOf && g.asOf < congressStart(congress) && (
        <p class="note small">This roster was recorded before the {ordinal(congress)} Congress began, so new members are missing until it is checked again.</p>
      )}

      {members.length === 0 ? <p class="note">No members recorded for this group yet.</p> : (
        <>
          <section class="card">
            <h2>Group averages</h2>
            <div class="group-meters">
              <div class="gm-row gm-head muted small"><span>Group average (click for why)</span><span>Each member’s score, 0–100 (line = average)</span></div>
              <div class="gm-row gm-cohesion">
                <div class="meter">
                  <Popover label="Cohesion: how often the group votes together. Show why." trigger={
                    <><span class="meter-label">Votes together (cohesion)</span>
                      {votes.state === 'loading' ? <span class="muted small">counting…</span> : <MeterBar score={coh?.pct ?? null} neutral />}
                      <span class="why" aria-hidden="true">why?</span></>}>
                    <p class="pop-title">Cohesion{coh?.pct != null && <> — <strong>{coh.pct.toFixed(1)}%</strong></>}</p>
                    <p>On each roll call, the share of the group's members voting Yea or Nay who sided with the group's own majority, averaged over every roll call since {coh ? fmtDate(coh.window) : '—'}. 50% = split down the middle every time; 100% = always unanimous.</p>
                    {coh && <p>{coh.votesUsed} roll calls counted (at least {coh.minMembers} members voting); unanimous on {coh.unanimous}.{coh.pct == null && ` Fewer than ${coh.minVotes} roll calls — not enough data.`}</p>}
                    <p class="pop-links"><a href="https://github.com/mattridenour56/politics-dashboard/blob/main/config/scoring.yaml" target="_blank" rel="noopener">Rules (dashboard → cohesion in config/scoring.yaml)</a> · {(ready(votes) ?? []).map((f) => <a key={`${f.chamber}${f.congress}`} href={dataUrl(votesPath(f.chamber, f.congress))} target="_blank" rel="noopener">{f.chamber} votes, {ordinal(f.congress)} Congress </a>)}</p>
                    <p class="muted small">A plain fact, not good or bad.</p>
                  </Popover>
                </div>
              </div>
              {METERS.map((m) => {
                const a = groupAverage(core, g.members, m.key);
                return (
                  <div class="gm-row" key={m.key}>
                    <Meter def={m} score={a.avg} sources={[{ label: 'meters.json', href: dataUrl('meters.json') }]}
                      extra={<p>Average of the {a.values.length} of {a.of} members who have a score{a.values.length ? ` (range ${Math.round(Math.min(...a.values))}–${Math.round(Math.max(...a.values))})` : ''}. Each member's own “why” is on their page.</p>} />
                    {a.values.length > 0 ? <DotStrip values={a.values} avg={a.avg} label={`${m.label} distribution`} /> : <span />}
                  </div>
                );
              })}
            </div>
          </section>

          <section class="card">
            <h2>Members</h2>
            <table class="dir">
              <thead><tr><th class="c-pin"><span class="sr">Watchlist</span></th><th>Name</th><th>Seat</th>{METERS.slice(0, 4).map((m) => <th key={m.key} class="num">{m.short}</th>)}</tr></thead>
              <tbody>
                {members.map((p) => (
                  <tr key={p.id}>
                    <td class="c-pin"><PinButton id={p.id} name={p.name} /></td>
                    <td class="c-name"><a href={memberHref(p.id)}><Photo src={p.photo} alt="" size={22} /><PartyTag party={p.party} /> {p.name}</a>
                      {leaderTitle.get(p.id) && <span class="muted small"> — {leaderTitle.get(p.id)}</span>}</td>
                    <td>{p.chamber === 'senate' ? 'Senate' : p.chamber === 'house' ? 'House' : ''} {seat(p)}</td>
                    {METERS.slice(0, 4).map((m) => {
                      const s = core.meters?.members[p.id]?.[m.key];
                      return <td key={m.key} class="num">{s == null ? <span class="muted small">—</span> : <MeterBar score={s} neutral={m.neutral} size="sm" />}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </>
  );
}

function CustomGroupTools({ id, name }: { id: string; name: string }) {
  const [n, setN] = useState(name);
  return (
    <>
      <Popover label="Rename or delete this group" trigger={<>Edit group ▾</>} class="btn-pop">
        <form class="row" onSubmit={(e) => { e.preventDefault(); setSettings((s) => ({ customGroups: s.customGroups.map((g) => (g.id === id ? { ...g, name: n.trim() || g.name } : g)) })); }}>
          <input aria-label="Group name" value={n} onInput={(e) => setN((e.target as HTMLInputElement).value)} />
          <button class="btn primary" type="submit">Rename</button>
        </form>
        <p class="muted small">To add people, tick them in the <a href="#/directory">directory</a> and make a new group; remove someone with “remove” below.</p>
        <button type="button" class="btn danger" onClick={() => { if (confirm(`Delete the group “${name}”?`)) { setSettings((s) => ({ customGroups: s.customGroups.filter((g) => g.id !== id) })); go('#/groups'); } }}>Delete group</button>
      </Popover>
      <CustomMembers id={id} />
    </>
  );
}

function CustomMembers({ id }: { id: string }) {
  const settings = useSettings();
  const { byId } = useCore();
  const g = settings.customGroups.find((x) => x.id === id);
  if (!g) return null;
  return (
    <Popover label="Remove members" trigger={<>Remove members ▾</>} class="btn-pop">
      <ul class="plain">
        {g.members.map((m) => (
          <li key={m}>{byId.get(m)?.name ?? m} <button type="button" class="link danger small"
            onClick={() => setSettings((s) => ({ customGroups: s.customGroups.map((x) => (x.id === id ? { ...x, members: x.members.filter((y) => y !== m) } : x)) }))}>remove</button></li>
        ))}
      </ul>
    </Popover>
  );
}

import { useMemo, useState } from 'preact/hooks';
import { useCore } from '../context';
import { dataUrl, ready, useData, useMajorBills, usePerson, useVotes, votesPath } from '../data';
import { fmtDate, PARTY_NAME, STAGE_TEXT } from '../format';
import { METERS } from '../meters';
import { groupHref, memberHref } from '../router';
import { POSITION_TEXT, position, voteKind } from '../votes';
import { Ext, InDC, PartyTag, Photo, PinButton } from '../components/bits';
import { Meter } from '../components/Meter';
import { Panel } from '../components/Panel';
import type { Person, SponsoredBill } from '../types';

const SOCIAL_LABEL: Record<string, string> = {
  twitter: 'X / Twitter', bluesky: 'Bluesky', facebook: 'Facebook', youtube: 'YouTube', instagram: 'Instagram',
  threads: 'Threads', mastodon: 'Mastodon', tiktok: 'TikTok', truthsocial: 'Truth Social',
};

export function Member({ id }: { id?: string }) {
  const { byId, today } = useCore();
  const row = id ? byId.get(id) : undefined;
  const person = usePerson(id ?? null);
  if (!id || !row) return <p class="note">No one with id “{id}” is in the current roster. <a href="#/directory">Back to the directory</a>.</p>;
  const p = ready(person);
  const file = dataUrl(`people/${id}.json`);

  return (
    <article class="member">
      <header class="m-head">
        <Photo src={row.photo} alt={`Photo of ${row.name}`} size={110} />
        <div class="m-id">
          <h1>{row.name} <PinButton id={row.id} name={row.name} /></h1>
          <p class="m-role">
            <PartyTag party={row.party} /> {row.party ? <a href={groupHref('party', row.party)}>{p?.partyFull ?? PARTY_NAME[row.party]}</a> : null}
            {p?.caucusWith && <span class="muted"> (caucuses with {p.caucusWith}s)</span>}
            {' · '}{row.role}
            {row.state && <> · <a href={groupHref('state', row.state)}>{p?.stateName ?? row.state}</a>{row.chamber === 'house' && row.district != null && (row.district === 0 ? ', at-large' : `, district ${row.district}`)}</>}
            {p?.stateRank && <span class="muted"> ({p.stateRank} senator{p.senateClass ? `, class ${p.senateClass}` : ''})</span>}
          </p>
          {p?.leadership?.filter((l) => !l.end).map((l) => <p class="m-lead" key={l.title}>{l.title}</p>)}
          {p?.department && <p>{p.department}</p>}
          <p class="muted small">
            {p?.term?.start && <>Term {fmtDate(p.term.start)} – {fmtDate(p.term.end)}. </>}
            {p?.servingSince?.congress && <>In Congress since {fmtDate(p.servingSince.congress)}. </>}
            <Ext href={p?.sources?.roster}>Roster source</Ext>
          </p>
          {today && <InDC voted={today.members[row.id]} date={today.date} />}
          {p && <Contact p={p} />}
        </div>
        <div class="m-actions">
          <a class="btn" href={`#/compare/${row.id}`}>Compare…</a>
        </div>
      </header>

      {person.state === 'loading' && <p class="muted">Loading details…</p>}
      {person.state === 'error' && <p class="error">Could not load this person's file ({person.message}).</p>}

      {p && row.chamber !== 'executive' && (
        <section class="meters" aria-label="Meters">
          {METERS.map((m) => (
            <Meter key={m.key} def={m} detail={p.meters?.[m.key] ?? null}
              sources={[{ label: 'inputs in this person’s data file', href: file }]} />
          ))}
          {p.meters?.computed && <p class="muted small meters-note">Computed {fmtDate(p.meters.computed)} with scoring rules version {p.meters.configVersion}. Click a meter to see why.</p>}
        </section>
      )}

      {p && row.chamber !== 'executive' && <CongressPanels p={p} file={file} />}
      {p && row.chamber === 'executive' && <ExecutivePanels p={p} />}
    </article>
  );
}

function Contact({ p }: { p: Person }) {
  const c = p.contact ?? {};
  const socials = Object.entries(p.social ?? {}).filter(([k, s]) => s?.url && SOCIAL_LABEL[k]);
  return (
    <div class="contact">
      {c.phone && <a class="btn" href={`tel:${c.phone.replace(/[^0-9+]/g, '')}`} title={c.office ?? ''}>☎ Call DC office · {c.phone}</a>}
      {c.website && <a class="btn" href={c.website} target="_blank" rel="noopener">Website</a>}
      {c.contactForm && <a class="btn" href={c.contactForm} target="_blank" rel="noopener">Contact form</a>}
      {socials.map(([k, s]) => <a class="btn btn-quiet" key={k} href={s.url!} target="_blank" rel="noopener">{SOCIAL_LABEL[k]}</a>)}
      {!c.phone && !c.website && <span class="muted small">No contact details listed.</span>}
    </div>
  );
}

function CongressPanels({ p, file }: { p: Person; file: string }) {
  const v = p.votes;
  const l = p.legislation;
  return (
    <div class="panels">
      <Panel title="Voting record" id="votes"
        summary={v ? <>{v.cast} of {v.held} roll calls cast · {v.missed} missed (this Congress)</> : 'no vote data'}>
        {() => <VotingRecord p={p} file={file} />}
      </Panel>
      <Panel title="Bills" id="bills"
        summary={l ? <>{l.sponsoredCount} sponsored · {l.cosponsoredCount} cosponsored</> : 'no bill data'}>
        {() => <Bills p={p} />}
      </Panel>
      <Panel title="Money" summary="campaign finance">
        {() => <Money p={p} />}
      </Panel>
      <Panel title="Committees and caucuses" summary={`${p.committees?.length ?? 0} committees · ${p.caucuses?.length ?? 0} caucuses`}>
        {() => <Committees p={p} />}
      </Panel>
      <Panel title="Campaign promises" summary="coming in Phase 7">
        {() => <p class="muted">Campaign promises and their monthly progress will be researched by a scheduled Claude task (Phase 7). Nothing is shown until then.</p>}
      </Panel>
      <Panel title="Issue allies" summary="coming in Phase 7">
        {() => <p class="muted">Who this member works with on each issue (shared votes, cosponsorships and caucuses) arrives in Phase 7.</p>}
      </Panel>
      <Panel title="News" summary="coming in Phase 6">
        {() => (
          <p class="muted">News links and footage arrive in Phase 6.
            {p.contact?.rss && <> Meanwhile, the member's own <a href={p.contact.rss} target="_blank" rel="noopener">press feed</a>.</>}</p>
        )}
      </Panel>
      <Panel title="More about this person" summary="outside profiles">
        {() => (
          <ul class="chips">
            {Object.entries(p.links ?? {}).flatMap(([k, u]) => (Array.isArray(u) ? u.map((x, i) => [`${k}${u.length > 1 ? ` ${i + 1}` : ''}`, x]) : u ? [[k, u]] : []))
              .map(([k, u]) => <li key={k}><a href={u as string} target="_blank" rel="noopener">{k}</a></li>)}
            <li><a href={file} target="_blank" rel="noopener">raw data file</a></li>
          </ul>
        )}
      </Panel>
    </div>
  );
}

const PAGE = 50;

function VotingRecord({ p, file }: { p: Person; file: string }) {
  const chamber = p.chamber === 'senate' ? 'senate' : 'house';
  const [full, setFull] = useState(false);
  const [kind, setKind] = useState('');
  const [topic, setTopic] = useState('');
  const [onlyMissed, setOnlyMissed] = useState(false);
  const [q, setQ] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const votes = useVotes(full ? [chamber] : null);
  const major = useMajorBills(full);
  const v = p.votes;
  const topicOf = useMemo(() => {
    const m = new Map<string, string>();
    for (const b of ready(major)?.bills ?? []) if (b.policyArea) m.set(b.id, b.policyArea);
    return m;
  }, [major]);

  const all = useMemo(() => {
    const f = ready(votes)?.[chamber];
    if (!f) return null;
    return f.votes.map((r) => ({
      id: r.id, date: r.date, question: r.question, description: r.description, bill: r.bill, result: r.result,
      position: position(f, r, p.id), source: r.source,
    })).filter((r) => r.position !== '.').reverse();
  }, [votes, chamber, p.id]);

  if (!v) return <p class="muted">No vote data for this member yet.</p>;
  const list = (all ?? v.recent.map((r) => ({ ...r }))).filter((r) =>
    (!kind || voteKind(r.question) === kind) &&
    (!topic || (r.bill && topicOf.get(r.bill.id) === topic)) &&
    (!onlyMissed || r.position === 'V') &&
    (!q || `${r.question} ${r.description ?? ''} ${r.bill?.label ?? ''}`.toLowerCase().includes(q.toLowerCase())));
  const topics = [...new Set(topicOf.values())].sort();

  return (
    <>
      <p>
        This Congress: <a href={dataUrl(votesPath(chamber))} target="_blank" rel="noopener">{v.held} roll calls held</a>, cast {v.cast}, missed {v.missed}
        {v.present ? `, answered “present” ${v.present}` : ''}.{' '}
        {v.partyLinePct != null && <>Voted with party on {v.partyLinePct}% of party-split votes. </>}
        <span class="muted small">{v.note}</span>
      </p>
      {!full ? (
        <p class="muted small">Showing the {v.recent.length} most recent votes. <button type="button" class="link" onClick={() => setFull(true)}>Load full record with filters</button> (about 1 MB).</p>
      ) : votes.state === 'loading' ? <p class="muted">Loading full record…</p> : votes.state === 'error' ? <p class="error">Could not load votes ({votes.message}).</p> : null}
      {full && all && (
        <div class="toolbar">
          <input type="search" placeholder="Search votes…" aria-label="Search votes" value={q} onInput={(e) => { setQ((e.target as HTMLInputElement).value); setLimit(PAGE); }} />
          <select aria-label="Kind of vote" value={kind} onChange={(e) => { setKind((e.target as HTMLSelectElement).value); setLimit(PAGE); }}>
            <option value="">All kinds</option>
            {['Passage', 'Amendment', 'Cloture', 'Nomination', 'Procedural', 'Other'].map((k) => <option key={k}>{k}</option>)}
          </select>
          <select aria-label="Topic" value={topic} onChange={(e) => { setTopic((e.target as HTMLSelectElement).value); setLimit(PAGE); }} title="Topic (policy area) is known for votes on major bills only">
            <option value="">All topics</option>
            {topics.map((t) => <option key={t}>{t}</option>)}
          </select>
          <label class="check"><input type="checkbox" checked={onlyMissed} onChange={() => { setOnlyMissed(!onlyMissed); setLimit(PAGE); }} /> Missed votes only</label>
          <span class="muted small">{list.length} votes</span>
        </div>
      )}
      <table class="votes">
        <thead><tr><th>Date</th><th>Vote</th><th>Their vote</th><th>Result</th></tr></thead>
        <tbody>
          {list.slice(0, limit).map((r) => (
            <tr key={r.id}>
              <td class="nowrap">{fmtDate(r.date)}</td>
              <td>
                {r.bill && <><a href={r.bill.url} target="_blank" rel="noopener">{r.bill.label}</a> · </>}{r.question}
                {r.description && <div class="muted small">{r.description}</div>}
              </td>
              <td><span class={`pos pos-${r.position}`}>{POSITION_TEXT[r.position] ?? r.position}</span></td>
              <td><a href={r.source} target="_blank" rel="noopener">{r.result}</a></td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, list.length - limit)} more</button>}
      {topic && <p class="muted small">Topic is known only for votes on major bills (policy area from Congress.gov).</p>}
      <p class="muted small">Sources: each result links to the official roll call. Summary from <a href={file} target="_blank" rel="noopener">this person’s data file</a>.</p>
    </>
  );
}

function Bills({ p }: { p: Person }) {
  const l = p.legislation;
  const [tab, setTab] = useState<'sponsored' | 'cosponsored'>('sponsored');
  const [stage, setStage] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const { byId } = useCore();
  if (!l) return <p class="muted">No bill data for this member yet.</p>;
  const list: SponsoredBill[] = (l[tab] ?? []).filter((b) => !stage || b.stage === stage);
  const counts = (l[tab] ?? []).reduce<Record<string, number>>((a, b) => ({ ...a, [b.stage]: (a[b.stage] ?? 0) + 1 }), {});
  return (
    <>
      <div class="toolbar">
        <fieldset class="seg"><legend class="sr">List</legend>
          <button type="button" aria-pressed={tab === 'sponsored'} onClick={() => { setTab('sponsored'); setLimit(PAGE); }}>Sponsored ({l.sponsoredCount})</button>
          <button type="button" aria-pressed={tab === 'cosponsored'} onClick={() => { setTab('cosponsored'); setLimit(PAGE); }}>Cosponsored ({l.cosponsoredCount})</button>
        </fieldset>
        <select aria-label="Stage" value={stage} onChange={(e) => { setStage((e.target as HTMLSelectElement).value); setLimit(PAGE); }}>
          <option value="">Every stage</option>
          {Object.entries(STAGE_TEXT).map(([k, t]) => <option key={k} value={k}>{t} ({counts[k] ?? 0})</option>)}
        </select>
      </div>
      {l.note && <p class="muted small">{l.note}</p>}
      <table class="bills-t">
        <thead><tr><th>Bill</th><th>Stage</th><th>{tab === 'sponsored' ? 'Cosponsors' : 'Sponsor'}</th><th>Introduced</th></tr></thead>
        <tbody>
          {list.slice(0, limit).map((b) => (
            <tr key={b.id}>
              <td><a href={b.url} target="_blank" rel="noopener"><strong>{b.label}</strong></a> {b.title}
                {b.latestAction && <div class="muted small">{fmtDate(b.latestAction.date)}: {b.latestAction.text}</div>}</td>
              <td><span class={`stage stage-${b.stage}`}>{STAGE_TEXT[b.stage] ?? b.stage}</span></td>
              <td>{tab === 'sponsored'
                ? <a href={b.url + '/cosponsors'} target="_blank" rel="noopener">{b.cosponsors ?? '—'}{b.cosponsorParties && Object.keys(b.cosponsorParties).length > 0 && <span class="muted small"> ({Object.entries(b.cosponsorParties).map(([k, n]) => `${n} ${k}`).join(', ')})</span>}</a>
                : b.sponsor ? (byId.get(b.sponsor) ? <a href={memberHref(b.sponsor)}>{byId.get(b.sponsor)!.name}</a> : <span title="Not a current member">{b.sponsor}</span>) : '—'}{tab === 'cosponsored' && b.sponsorParty && <span class="muted small"> ({b.sponsorParty})</span>}</td>
              <td class="nowrap">{fmtDate(b.introduced)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, list.length - limit)} more</button>}
      <p class="muted small">Source: Congress.gov, via <a href={dataUrl(`people/${p.id}.json`)} target="_blank" rel="noopener">this person’s data file</a>.</p>
    </>
  );
}

function Money({ p }: { p: Person }) {
  const money = useData<unknown>(`money/${p.id}.json`);
  const fec = p.links?.fec;
  const fecLinks = Array.isArray(fec) ? fec : fec ? [fec] : [];
  return (
    <>
      {money.state === 'loading' && <p class="muted">Checking for money data…</p>}
      {money.state === 'error' && (
        <p class="note">Campaign-money data (size buckets, home vs out-of-state, top donors) arrives with Phase 4, which hasn't run yet. Nothing is estimated in the meantime.</p>
      )}
      {money.state === 'ready' && <p class="note">Money data exists for this member but its layout isn't documented yet; open <a href={dataUrl(`money/${p.id}.json`)} target="_blank" rel="noopener">the raw file</a>.</p>}
      {fecLinks.length > 0 && (
        <p>Official filings on the FEC: {fecLinks.map((u, i) => <>{i > 0 && ', '}<a href={u} target="_blank" rel="noopener">{u.split('/').filter(Boolean).pop()}</a></>)}
          {typeof p.links?.opensecrets === 'string' && <> · <a href={p.links.opensecrets} target="_blank" rel="noopener">OpenSecrets profile</a></>}</p>
      )}
    </>
  );
}

function Committees({ p }: { p: Person }) {
  return (
    <div class="grid2">
      <div>
        <h3>Committees</h3>
        {!p.committees?.length ? <p class="muted">None listed.</p> : (
          <ul class="plain">
            {p.committees.map((c) => (
              <li key={c.id}>
                <a href={groupHref('committee', c.id)}>{c.name}</a>{c.title && <strong> — {c.title}</strong>}
                <span class="muted small"> ({c.side}{c.rank ? `, rank ${c.rank}` : ''})</span>
                {c.subcommittees.length > 0 && (
                  <ul class="sub small">{c.subcommittees.map((s) => <li key={s.id}>{s.name}{s.title && ` — ${s.title}`}</li>)}</ul>
                )}
              </li>
            ))}
          </ul>
        )}
        <p class="small"><Ext href={p.sources?.committees}>Source</Ext></p>
      </div>
      <div>
        <h3>Caucuses</h3>
        {!p.caucuses?.length ? <p class="muted">None on record in our caucus list.</p> : (
          <ul class="plain">
            {p.caucuses.map((c) => <li key={c.id}><a href={groupHref('caucus', c.id)}>{c.name}</a> <span class="small"><Ext href={c.source}>source</Ext></span></li>)}
          </ul>
        )}
        <p class="muted small">Only caucuses with published rosters are tracked; <Ext href={p.sources?.caucuses}>the list</Ext>.</p>
      </div>
    </div>
  );
}

function ExecutivePanels({ p }: { p: Person }) {
  const fr = p.federalRegister;
  return (
    <div class="panels">
      {p.verify && <p class="note small">Some details still need checking: {p.verifyNote}</p>}
      <Panel title="Contact" open>
        {() => (
          <p>{p.contact?.website ? <a class="btn" href={p.contact.website} target="_blank" rel="noopener">Website</a> : <span class="muted">No website listed.</span>}
            {p.contact?.phone && <a class="btn" href={`tel:${p.contact.phone}`}>☎ {p.contact.phone}</a>}</p>
        )}
      </Panel>
      <Panel title="Policy actions" summary="executive orders, rules — Phase 6" open>
        {() => (
          <p class="muted">Actions from the Federal Register arrive in Phase 6.
            {fr?.agencyUrl && <> Meanwhile: <a href={fr.agencyUrl} target="_blank" rel="noopener">this agency on the Federal Register</a>.</>}
            {fr?.presidentUrl && <> <a href={fr.presidentUrl} target="_blank" rel="noopener">Presidential documents</a>.</>}</p>
        )}
      </Panel>
      <Panel title="News" summary="Phase 6">{() => <p class="muted">News links arrive in Phase 6.</p>}</Panel>
      {p.notes && p.notes.length > 0 && <p class="muted small">{p.notes.join(' ')}</p>}
      <p class="muted small">Source: <Ext href={p.sources?.roster}>whitehouse.gov</Ext> · <Ext href={p.sources?.config}>config/executive.yaml</Ext>{p.sources?.checked && ` (checked ${fmtDate(p.sources.checked)})`}</p>
    </div>
  );
}

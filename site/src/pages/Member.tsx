import { useMemo, useState } from 'preact/hooks';
import { useCore } from '../context';
import { currentCongress, dataUrl, ready, useMajorBills, usePerson, useVotes, votesPath } from '../data';
import { fmtDate, ordinal, money, PARTY_NAME, STAGE_TEXT } from '../format';
import { MoneyPanel } from '../components/MoneyPanel';
import { NewsPanel } from '../components/NewsPanel';
import { PromisesPanel } from '../components/PromisesPanel';
import { AlliesPanel } from '../components/AlliesPanel';
import { ExecActions } from '../components/ExecActions';
import { METERS } from '../meters';
import { groupHref } from '../router';
import { Former } from './Former';
import { POSITION_TEXT, position, voteKind } from '../votes';
import { Ext, InDC, PartyTag, PersonLink, Photo, PinButton } from '../components/bits';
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
  const person = usePerson(row ? row.id : null);
  if (!id) return <p class="note">No person chosen. <a href="#/directory">Back to the directory</a>.</p>;
  if (!row) return <Former id={id} />;
  // The file is small: wait for it, so the page appears once instead of jumping about.
  if (person.state === 'loading') return <p class="muted">Loading {row.name}…</p>;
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

      {person.state === 'error' && <p class="error">Could not load this person's file ({person.message}).</p>}

      {p && row.chamber !== 'executive' && (
        <section class="meters" aria-label="Meters">
          {METERS.map((m) => (
            <Meter key={m.key} def={m} detail={p.meters?.[m.key] ?? null}
              sources={m.key === 'donorSources' ? [{ label: 'money details (FEC)', href: dataUrl(`money/${row.id}.json`) }, { label: 'inputs in this person’s data file', href: file }] : [{ label: 'inputs in this person’s data file', href: file }]} />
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
  const now = ordinal(currentCongress(useCore()));
  const old = p.previousCongress;
  return (
    <div class="panels">
      <Panel title="Voting record" id="votes"
        summary={v ? <>{v.cast} of {v.held} roll calls cast · {v.missed} missed ({ordinal(v.congress)} Congress)</> : `no roll calls yet in the ${now} Congress${old?.votes ? `; ${ordinal(old.congress)} inside` : ''}`}>
        {() => <VotingRecord p={p} file={file} />}
      </Panel>
      <Panel title="Bills" id="bills"
        summary={l ? <>{l.sponsoredCount} sponsored · {l.cosponsoredCount} cosponsored ({ordinal(l.congress)} Congress)</> : 'no bill data'}>
        {() => <Bills p={p} />}
      </Panel>
      <Panel title="Money" id="money"
        summary={p.money?.cycle ? <>{money(p.money.raised)} raised in {p.money.cycle - 1}–{p.money.cycle} · {p.money.smallDollarPct ?? '—'}% small-dollar · {p.money.pacPct ?? '—'}% PAC</> : 'campaign finance (FEC)'}>
        {() => <MoneyPanel p={p} />}
      </Panel>
      <Panel title="Committees and caucuses" summary={`${p.committees?.length ?? 0} committees · ${p.caucuses?.length ?? 0} caucuses`}>
        {() => <Committees p={p} />}
      </Panel>
      <Panel title="Campaign promises" id="promises"
        summary={p.meters?.promiseAdherence?.score != null ? <>adherence {Math.round(p.meters.promiseAdherence.score)}/100 · {p.meters.promiseAdherence.inputs?.promises as number} promises, reviewed every few months</> : 'from their archived campaign site, reviewed every few months'}>
        {() => <PromisesPanel id={p.id} meter={p.meters?.promiseAdherence} />}
      </Panel>
      <Panel title="Issue allies" id="allies" summary="where they stand on each issue, and who works with them">
        {() => <AlliesPanel id={p.id} />}
      </Panel>
      <Panel title="News" id="news" summary="stories from the last 30 days, footage links">
        {() => <NewsPanel id={p.id} rss={p.contact?.rss} />}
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
  const old = p.previousCongress?.votes ? p.previousCongress : undefined;
  const [past, setPast] = useState(!p.votes && !!old);
  const [wantFull, setFull] = useState(false);
  const full = wantFull || past;   // only the newest Congress keeps a short list in the person's file
  const v = past && old ? { ...old.votes!, congress: old.congress, note: '', recent: [] } : p.votes;
  const chamber = v?.chamber === 'senate' ? 'senate' : 'house';
  const [kind, setKind] = useState('');
  const [topic, setTopic] = useState('');
  const [onlyMissed, setOnlyMissed] = useState(false);
  const [q, setQ] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const votes = useVotes(full && v ? [chamber] : null, v ? [v.congress] : []);
  const major = useMajorBills(full);
  const topicOf = useMemo(() => {
    const m = new Map<string, string>();
    for (const b of ready(major)?.bills ?? []) if (b.policyArea) m.set(b.id, b.policyArea);
    return m;
  }, [major]);

  const all = useMemo(() => {
    const f = ready(votes)?.find((x) => x.chamber === chamber && x.congress === v?.congress);
    if (!f) return null;
    return f.votes.map((r) => ({
      id: r.id, date: r.date, question: r.question, description: r.description, bill: r.bill, result: r.result,
      position: position(f, r, p.id), source: r.source,
    })).filter((r) => r.position !== '.').reverse();
  }, [votes, chamber, v?.congress, p.id]);

  const now = currentCongress(useCore());
  if (!v) return <p class="muted">No roll-call votes by this member yet in the {ordinal(now)} Congress.</p>;
  const list = (all ?? v.recent.map((r) => ({ ...r }))).filter((r) =>
    (!kind || voteKind(r.question) === kind) &&
    (!topic || (r.bill && topicOf.get(r.bill.id) === topic)) &&
    (!onlyMissed || r.position === 'V') &&
    (!q || `${r.question} ${r.description ?? ''} ${r.bill?.label ?? ''}`.toLowerCase().includes(q.toLowerCase())));
  const topics = [...new Set(topicOf.values())].sort();

  return (
    <>
      {old && (
        <fieldset class="seg"><legend class="sr">Congress</legend>
          <button type="button" aria-pressed={!past} disabled={!p.votes} onClick={() => { setPast(false); setLimit(PAGE); }}>{ordinal(p.votes?.congress ?? now)} Congress{!p.votes && ' (no votes yet)'}</button>
          <button type="button" aria-pressed={past} onClick={() => { setPast(true); setLimit(PAGE); }}>{ordinal(old.congress)} Congress</button>
        </fieldset>
      )}
      <p>
        {ordinal(v.congress)} Congress: <a href={dataUrl(votesPath(chamber, v.congress))} target="_blank" rel="noopener">{v.held} roll calls held</a>, cast {v.cast}, missed {v.missed}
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
  const old = p.previousCongress;
  const [past, setPast] = useState(!p.legislation?.sponsoredCount && !p.legislation?.cosponsoredCount && !!old);
  const [tab, setTab] = useState<'sponsored' | 'cosponsored'>('sponsored');
  const [stage, setStage] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const pick = old && (
    <fieldset class="seg"><legend class="sr">Congress</legend>
      <button type="button" aria-pressed={!past} disabled={!l} onClick={() => setPast(false)}>{ordinal(l?.congress ?? old.congress + 1)} Congress</button>
      <button type="button" aria-pressed={past} onClick={() => setPast(true)}>{ordinal(old.congress)} Congress</button>
    </fieldset>
  );
  if (past && old) return <>{pick}<PastBills p={p} /></>;
  if (!l) return <p class="muted">No bill data for this member yet.</p>;
  const list: SponsoredBill[] = (l[tab] ?? []).filter((b) => !stage || b.stage === stage);
  const counts = (l[tab] ?? []).reduce<Record<string, number>>((a, b) => ({ ...a, [b.stage]: (a[b.stage] ?? 0) + 1 }), {});
  return (
    <>
      {pick}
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
                : b.sponsor ? <PersonLink id={b.sponsor} /> : '—'}{tab === 'cosponsored' && b.sponsorParty && <span class="muted small"> ({b.sponsorParty})</span>}</td>
              <td class="nowrap">{fmtDate(b.introduced)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length === 0 && <p class="muted">None{stage ? ' at this stage' : ` yet in the ${ordinal(l.congress)} Congress`}.</p>}
      {list.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, list.length - limit)} more</button>}
      <p class="muted small">Source: Congress.gov, via <a href={dataUrl(`people/${p.id}.json`)} target="_blank" rel="noopener">this person’s data file</a>.</p>
    </>
  );
}

/** Bills they sponsored in the Congress before this one (cosponsored bills are only counted). */
function PastBills({ p }: { p: Person }) {
  const [limit, setLimit] = useState(PAGE);
  const o = p.previousCongress!;
  return (
    <>
      <p>
        {ordinal(o.congress)} Congress: {o.sponsoredCount} sponsored, <a href={`https://www.congress.gov/member/${p.id}`} target="_blank" rel="noopener">{o.cosponsoredCount} cosponsored</a> (that list is on Congress.gov).
      </p>
      <table class="bills-t">
        <thead><tr><th>Bill</th><th>Stage</th><th>Cosponsors</th><th>Introduced</th></tr></thead>
        <tbody>
          {o.sponsored.slice(0, limit).map((b) => (
            <tr key={b.id}>
              <td><a href={b.url} target="_blank" rel="noopener"><strong>{b.label}</strong></a> {b.title}
                {b.latestAction && <div class="muted small">{fmtDate(b.latestAction.date)}: {b.latestAction.text}</div>}</td>
              <td><span class={`stage stage-${b.stage}`}>{STAGE_TEXT[b.stage] ?? b.stage}</span></td>
              <td><a href={b.url + '/cosponsors'} target="_blank" rel="noopener">{b.cosponsors ?? '—'}</a></td>
              <td class="nowrap">{fmtDate(b.introduced)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {o.sponsored.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, o.sponsored.length - limit)} more</button>}
      <p class="muted small">Source: Congress.gov, via <a href={dataUrl(`people/${p.id}.json`)} target="_blank" rel="noopener">this person’s data file</a>.</p>
    </>
  );
}

function Committees({ p }: { p: Person }) {
  return (
    <div class="grid2">
      <div>
        <h3>Committees</h3>
        {!p.committees?.length ? <p class="muted">None listed. (Seats are handed out again at the start of each Congress, which takes a few weeks.)</p> : (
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
      <Panel title="Policy actions" id="actions" summary={fr?.presidentUrl ? 'executive orders, memoranda, proclamations (last 90 days)' : 'final and proposed rules, notices (last 90 days)'} open>
        {() => <ExecActions id={p.id} />}
      </Panel>
      <Panel title="News" id="news" summary="stories from the last 30 days, footage links">{() => <NewsPanel id={p.id} />}</Panel>
      {p.notes && p.notes.length > 0 && <p class="muted small">{p.notes.join(' ')}</p>}
      <p class="muted small">Source: <Ext href={p.sources?.roster}>whitehouse.gov</Ext> · <Ext href={p.sources?.config}>config/executive.yaml</Ext>{p.sources?.checked && ` (checked ${fmtDate(p.sources.checked)})`}</p>
    </div>
  );
}

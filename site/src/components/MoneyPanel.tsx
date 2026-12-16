import { useState } from 'preact/hooks';
import { STATE_NAMES } from '../config';
import { dataUrl, useData } from '../data';
import { fmtDate, money, moneyFull } from '../format';
import type { MoneyCycle, MoneyEntity, MoneyFile, Person } from '../types';

/** Money panel on a member page: data/money/{id}.json, loaded when the panel opens. */
export function MoneyPanel({ p }: { p: Person }) {
  const file = useData<MoneyFile>(`money/${p.id}.json`);
  const [cycleSel, setCycle] = useState<string | null>(null);
  const fec = p.links?.fec;
  const fecLinks = Array.isArray(fec) ? fec : fec ? [fec] : [];

  if (file.state === 'loading') return <p class="muted">Loading campaign money…</p>;
  if (file.state === 'error') {
    return (
      <>
        <p class="note">Campaign-money data for this member hasn't been fetched yet (it refreshes weekly). Nothing is estimated in the meantime.</p>
        {fecLinks.length > 0 && <p>Official filings: {fecLinks.map((u, i) => <>{i > 0 && ', '}<a href={u} target="_blank" rel="noopener">{u.split('/').filter(Boolean).pop()}</a></>)}</p>}
      </>
    );
  }
  const m = file.data;
  const src = dataUrl(`money/${p.id}.json`);
  const cycles = m.cycles.map(String).filter((c) => m.byCycle[c]);
  const cyc = cycleSel ?? (cycles.find((c) => m.byCycle[c]?.totals) ?? cycles[0]);
  const c = cyc ? m.byCycle[cyc] : undefined;

  return (
    <div class="money">
      <p class="money-head">
        {m.committee ? <>Campaign committee: <a href={m.committee.url} target="_blank" rel="noopener">{titleCase(m.committee.name)}</a></> : 'No campaign committee found.'}
        {m.candidate && <> · <a href={m.candidate.url} target="_blank" rel="noopener">FEC candidate {m.candidate.id}</a></>}
        <span class="muted small"> · fetched {fmtDate(m.fetched)}</span>
      </p>
      {m.notes.length > 0 && <p class="note small">{m.notes.join(' ')}</p>}
      {cycles.length > 1 && (
        <fieldset class="seg"><legend class="sr">Election cycle</legend>
          {cycles.map((k) => <button type="button" key={k} aria-pressed={k === cyc} onClick={() => setCycle(k)}>{Number(k) - 1}–{k} cycle</button>)}
        </fieldset>
      )}
      {c && <CycleView c={c} homeState={m.homeState} />}
      {m.outside && cyc && <Outside m={m} cyc={cyc} />}
      <p class="muted small">Source: <a href="https://www.fec.gov/data/" target="_blank" rel="noopener">Federal Election Commission</a> via the OpenFEC API; every figure links to its FEC page. Raw: <a href={src} target="_blank" rel="noopener">this member's money file</a>.</p>
    </div>
  );
}

function CycleView({ c, homeState }: { c: MoneyCycle; homeState: string | null }) {
  const t = c.totals;
  if (!t) return <p class="muted">No FEC totals for the {c.cycle} cycle yet.</p>;
  const L = c.links.raising;
  const fig = (label: string, v: number | null, note?: string) => (
    <div class="fig"><div class="fig-label">{label}</div><a class="fig-num" href={L} target="_blank" rel="noopener" title={`${moneyFull(v)} — open on fec.gov`}>{money(v)}</a>{note && <div class="muted small">{note}</div>}</div>
  );
  const base = t.contributions;
  const parts = [
    { k: 'small', label: 'Small gifts (under $200, unitemized)', v: t.individualUnitemized },
    { k: 'large', label: 'Larger individual gifts (itemized)', v: t.individualItemized },
    { k: 'pac', label: 'PACs and other committees', v: t.pac },
    { k: 'party', label: 'Party committees', v: t.party },
    { k: 'self', label: 'The candidate', v: t.candidateContributions },
  ].filter((x) => (x.v ?? 0) > 0);
  return (
    <>
      <p class="muted small">{fmtDate(t.coverageStart)} – {fmtDate(t.coverageEnd)}{t.lastReport && ` · latest report: ${t.lastReport.toLowerCase()}`}</p>
      <div class="figs">
        {fig('Raised', t.receipts, 'everything received')}
        {fig('Given directly', base, 'individuals, PACs, party, candidate')}
        {fig('Joint-fundraising transfers', t.transfersFromAuthorized, 'from committees that raise for several campaigns')}
        {fig('Self-funding', t.candidateSelfFunding, 'candidate gifts + loans')}
        {fig('Spent', t.disbursements)}
        {fig('Cash on hand', t.cashOnHand)}
        {fig('Debts', t.debts)}
      </div>

      {base != null && base > 0 && parts.length > 0 && (
        <section class="money-sec">
          <h3>Where the money given directly comes from</h3>
          <StackBar parts={parts.map((x) => ({ ...x, v: x.v ?? 0 }))} total={base} href={L} />
        </section>
      )}

      {c.bySize && c.bySize.length > 0 && (
        <section class="money-sec">
          <h3>Individual gifts by size</h3>
          <Bars rows={c.bySize.map((b) => ({ label: b.label, v: b.total ?? 0, sub: b.count != null ? `${b.count.toLocaleString()} donors` : 'includes unitemized gifts', href: L }))} />
          <p class="muted small">Sizes are each donor's total for the cycle. “Under $200” includes small gifts the campaign itemized anyway, so it can be larger than the unitemized total above.</p>
        </section>
      )}

      {c.byState && (
        <section class="money-sec">
          <h3>Home state vs. out of state</h3>
          {c.byState.itemizedTotal ? (
            <>
              <StackBar total={c.byState.itemizedTotal} href={L} parts={[
                { k: 'home', label: `From ${STATE_NAMES[homeState ?? ''] ?? homeState ?? 'home state'}`, v: c.byState.home ?? 0 },
                { k: 'away', label: 'From other states', v: c.byState.outOfState ?? 0 },
              ]} />
              <p class="small">Top states: {c.byState.top.slice(0, 6).map((s, i) => <>{i > 0 && ' · '}<a href={s.url} target="_blank" rel="noopener">{s.state} {money(s.total)}</a></>)}</p>
            </>
          ) : <p class="muted">No itemized gifts with an address yet.</p>}
          <p class="muted small">{c.byState.note}</p>
        </section>
      )}

      <div class="grid2 money-tops">
        <section class="money-sec">
          <h3>Top employers of individual donors</h3>
          <Entities rows={c.topEmployers} empty="No employer data." />
          <p class="muted small">Gifts from people who work there, added up; not money from the employer itself.</p>
        </section>
        <section class="money-sec">
          <h3>Top committees giving</h3>
          <Entities rows={c.topCommittees} empty="No committee gifts reported." showKind />
          <p class="muted small">As reported by the giving committees (their payments to this campaign).</p>
        </section>
      </div>
    </>
  );
}

function Outside({ m, cyc }: { m: MoneyFile; cyc: string }) {
  const o = m.outside!;
  const ie = o.independentExpenditures[cyc];
  return (
    <details class="money-outside">
      <summary>Outside spending and leadership PACs</summary>
      {ie && (
        <>
          <p>
            Outside groups spent <a href={ie.url} target="_blank" rel="noopener"><strong>{money(ie.support)}</strong> supporting</a> and{' '}
            <a href={ie.url} target="_blank" rel="noopener"><strong>{money(ie.oppose)}</strong> opposing</a> this member in {Number(cyc) - 1}–{cyc}.
          </p>
          <div class="grid2">
            <div><h3 class="small">Biggest supporters</h3><Entities rows={ie.topSupport} empty="None reported." /></div>
            <div><h3 class="small">Biggest opponents</h3><Entities rows={ie.topOppose} empty="None reported." /></div>
          </div>
        </>
      )}
      <p class="muted small">{o.note}</p>
      <h3 class="small">Leadership PACs sponsored by this member</h3>
      {o.leadershipPacs.length === 0 ? <p class="muted small">None on file.</p> : (
        <ul class="plain">{o.leadershipPacs.map((l) => <li key={l.id}><a href={l.url} target="_blank" rel="noopener">{titleCase(l.name)}</a> <span class="muted small">{l.designation}</span></li>)}</ul>
      )}
    </details>
  );
}

function Entities({ rows, empty, showKind }: { rows: MoneyEntity[] | null; empty: string; showKind?: boolean }) {
  if (!rows || rows.length === 0) return <p class="muted small">{empty}</p>;
  return (
    <table class="ent">
      <tbody>
        {rows.map((r, i) => (
          <tr key={r.url + i}>
            <td><a href={r.url} target="_blank" rel="noopener">{titleCase(r.name)}</a>{showKind && r.kind && <span class="muted small"> · {r.kind}</span>}</td>
            <td class="num">{money(r.total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** One horizontal bar split into labelled parts; the legend repeats every % and amount in text. */
function StackBar({ parts, total, href }: { parts: { k: string; label: string; v: number }[]; total: number; href: string }) {
  return (
    <>
      <div class="stack" role="img" aria-label={parts.map((p) => `${p.label} ${Math.round((100 * p.v) / total)}%`).join(', ')}>
        {parts.map((p, i) => <span key={p.k} class={`stack-part sp-${i}`} style={{ width: `${Math.max(0, (100 * p.v) / total)}%` }} />)}
      </div>
      <ul class="legend">
        {parts.map((p, i) => (
          <li key={p.k}><span class={`sw sp-${i}`} aria-hidden="true" />{p.label}: <a href={href} target="_blank" rel="noopener"><strong>{Math.round((100 * p.v) / total)}%</strong> ({money(p.v)})</a></li>
        ))}
      </ul>
    </>
  );
}

function Bars({ rows }: { rows: { label: string; v: number; sub?: string; href: string }[] }) {
  const max = Math.max(...rows.map((r) => r.v), 1);
  return (
    <table class="hbars">
      <tbody>
        {rows.map((r) => (
          <tr key={r.label}>
            <th scope="row">{r.label}</th>
            <td class="hb-cell"><span class="hb" style={{ width: `${(100 * r.v) / max}%` }} /></td>
            <td class="num"><a href={r.href} target="_blank" rel="noopener">{money(r.v)}</a> {r.sub && <span class="muted small">{r.sub}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** FEC names are ALL CAPS; soften for reading (keeps short acronyms like PAC, LLC). */
function titleCase(s: string | null | undefined): string {
  if (!s) return '—';
  if (s !== s.toUpperCase()) return s;
  return s.toLowerCase().replace(/\b([a-z])([a-z']*)/g, (w, a: string, b: string) =>
    ['pac', 'llc', 'inc', 'usa', 'us', 'ibew', 'nea', 'aipac', 'afl', 'cio', 'llp', 'ii', 'iii'].includes(w) ? w.toUpperCase() : a.toUpperCase() + b);
}

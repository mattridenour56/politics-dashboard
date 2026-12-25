import { SCORING, SCORING_URL } from '../config';
import { dataUrl, ready, useHeld, usePromises } from '../data';
import { fmtDate } from '../format';
import { MeterBar } from './Meter';
import type { CampaignPromise, MeterDetail, PromiseProgress, PromiseStatus } from '../types';

const ORDER: PromiseStatus[] = ['kept', 'making_progress', 'no_visible_action', 'moved_against', 'broken'];
const label = (s: string) => SCORING.promises.labels[s] ?? s;

export function StatusChip({ status }: { status: string }) {
  return <span class={`pstatus pstatus-${status}`} title={SCORING.promises.definitions[status]}>{label(status)}</span>;
}

const NO_PROMISES: Record<string, string> = {
  no_campaign_site: 'No campaign website could be found for their most recent election.',
  no_snapshots: 'The Wayback Machine has no copy of their campaign site from before the election.',
  no_specific_promises: 'Their campaign site was found, but it made no specific, checkable promises (only general statements).',
};

/** Campaign promises with archived quotes and dated progress (ai/promises/{id}.json). */
export function PromisesPanel({ id, meter }: { id: string; meter: MeterDetail | null | undefined }) {
  const f = usePromises(id);
  const held = ready(useHeld(f.state === 'error'))?.held.some((h) => h.file === `ai/promises/${id}.json`);
  if (f.state === 'loading') return <p class="muted">Loading promises…</p>;
  if (held) return <p class="muted">The latest review was held back because it did not pass its checks. See <a href="#/status">status</a>.</p>;
  if (f.state === 'error') {
    return (
      <p class="muted">
        Not reviewed yet. A scheduled Claude task reviews a few members every day (everyone about once every three to four months): it finds
        their campaign promises on an archived copy of their campaign site, then checks their record at each review.
      </p>
    );
  }
  const d = f.data;
  const src = dataUrl(`ai/promises/${id}.json`);
  const live = d.promises.filter((p) => !p.retired);
  const counts = ORDER.map((s) => [s, live.filter((p) => p.status === s).length] as const).filter(([, n]) => n > 0);
  const c = d.campaign;
  return (
    <>
      <div class="prom-head">
        <div>
          <div class="side-label">Promise adherence</div>
          <MeterBar score={meter?.score ?? null} />
          <p class="small">{meter?.explanation ?? 'Computed by the nightly data run from the statuses below.'}{' '}
            <a href={SCORING_URL} target="_blank" rel="noopener">Points per status</a>.</p>
        </div>
        {counts.length > 0 && (
          <ul class="chips">
            {counts.map(([s, n]) => <li key={s}><StatusChip status={s} /> {n}</li>)}
          </ul>
        )}
      </div>
      {d.status !== 'ok' && <p class="note small">{NO_PROMISES[d.status] ?? d.status}{d.note ? ` ${d.note}` : ''}</p>}
      {d.status === 'ok' && d.note && <p class="muted small">{d.note}</p>}

      {live.map((p) => <PromiseCard key={p.id} p={p} />)}
      {d.promises.filter((p) => p.retired).length > 0 && (
        <details class="small"><summary>Retired promises</summary>
          {d.promises.filter((p) => p.retired).map((p) => <p key={p.id}>{p.text} <span class="muted">— retired {fmtDate(p.retired!.date)}: {p.retired!.reason}</span></p>)}
        </details>
      )}

      <p class="muted small">
        Promises come from {c.office ? `their ${c.office} campaign` : 'their campaign'}
        {c.election ? ` for the ${fmtDate(c.election)} election` : ''}
        {c.site && <>: <a href={c.site} target="_blank" rel="noopener">campaign site</a></>}
        {c.siteSource && <> (found via <a href={c.siteSource} target="_blank" rel="noopener">this page</a>)</>}
        {c.snapshots.length > 0 && <>, read from {c.snapshots.length} archived page{c.snapshots.length > 1 ? 's' : ''} on the Wayback Machine
          {' '}({c.snapshots.map((s, i) => <>{i > 0 && ', '}<a href={s.url} target="_blank" rel="noopener">{s.page}, {fmtDate(s.date)}</a></>)})</>}
        {c.cdxQuery && <> · <a href={c.cdxQuery} target="_blank" rel="noopener">archive search</a></>}.
        {' '}Researched and reviewed by Claude, an AI model, which can make mistakes; last review {fmtDate(d.lastReview)}. <a href="#/methods">How reviews work</a>.
        {' '}Each progress entry links to its evidence. <a href={src} target="_blank" rel="noopener">Data file</a>.
      </p>
    </>
  );
}

function PromiseCard({ p }: { p: CampaignPromise }) {
  const timeline = [...p.progress].reverse();
  return (
    <div class="promise">
      <div class="promise-top">
        <StatusChip status={p.status} />
        <strong>{p.text}</strong>
        <span class="muted small">{p.topic}{p.issue && <> · <a href={`#/issues/${p.issue}`}>issue page</a></>}</span>
      </div>
      <blockquote class="small">“{p.quote}” <a href={p.source} target="_blank" rel="noopener">archived campaign page, {fmtDate(p.snapshotDate)}</a></blockquote>
      <details>
        <summary class="small">Progress timeline ({p.progress.length} {p.progress.length === 1 ? 'entry' : 'entries'}, latest {fmtDate(p.progress[p.progress.length - 1]?.date)})</summary>
        <ol class="timeline">
          {timeline.map((e, i) => <Entry key={i} e={e} />)}
        </ol>
      </details>
    </div>
  );
}

function Entry({ e }: { e: PromiseProgress }) {
  return (
    <li>
      <div class="small"><strong>{fmtDate(e.date)}</strong> <StatusChip status={e.status} />{' '}
        <span class="muted">{e.baseline ? 'term so far' : 'period'}: {fmtDate(e.period.from)} – {fmtDate(e.period.to)}</span></div>
      <p class="small">{e.summary}</p>
      {e.evidence.length > 0 && (
        <ul class="plain small">
          {e.evidence.map((x, i) => (
            <li key={i}><span class="ev-kind">{x.kind.replace('_', ' ')}</span> <a href={x.url} target="_blank" rel="noopener">{x.text}</a>
              {x.date && <span class="muted"> · {fmtDate(x.date)}</span>}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

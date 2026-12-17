import { useState } from 'preact/hooks';
import { dataUrl, useExecFile } from '../data';
import { fmtDate } from '../format';
import type { ExecItem, ExecSearch } from '../types';

/** One Federal Register action (or press release) as a timeline row. */
export function ExecRow({ it }: { it: ExecItem }) {
  return (
    <li class={`tl-item tl-${it.kind}`}>
      <span class="tl-date nowrap">{fmtDate(it.date)}</span>
      <div>
        <span class={`kind kind-${it.kind}`}>{it.kindText}{it.number ? ` ${it.number}` : ''}</span>{' '}
        <a href={it.url} target="_blank" rel="noopener">{it.title}</a>
        <div class="muted small">
          {it.signed && <>Signed {fmtDate(it.signed)}. </>}
          {it.agencies.length > 0 && <>{it.agencies.join(', ')}. </>}
          {it.effective && <>Effective {fmtDate(it.effective)}. </>}
          {it.commentsClose && <>Comments close {fmtDate(it.commentsClose)}. </>}
          {it.pdf && <a href={it.pdf} target="_blank" rel="noopener">PDF</a>}
        </div>
        {it.abstract && <div class="small tl-abs">{it.abstract}</div>}
      </div>
    </li>
  );
}

export function Searches({ s }: { s: ExecSearch[] }) {
  return <>{s.map((x, i) => <span key={x.url}>{i > 0 && ' · '}<a href={x.url} target="_blank" rel="noopener">{x.label}</a></span>)}</>;
}

const PAGE = 25;

/** Full list of one person's actions (executive/{id}.json) with filters. */
export function ExecActions({ id }: { id: string }) {
  const f = useExecFile(id);
  const [kind, setKind] = useState('');
  const [routine, setRoutine] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  if (f.state === 'loading') return <p class="muted">Loading actions…</p>;
  if (f.state === 'error') return <p class="muted">No actions file yet ({f.message}).</p>;
  const d = f.data;
  const kinds = Object.keys(d.counts);
  const list = d.items.filter((i) => (!kind || i.kind === kind) && (routine || !i.routine));
  return (
    <>
      {d.items.length > 0 && (
        <div class="toolbar">
          <select aria-label="Kind of action" value={kind} onChange={(e) => { setKind((e.target as HTMLSelectElement).value); setLimit(PAGE); }}>
            <option value="">All kinds ({d.items.length})</option>
            {kinds.map((k) => <option key={k} value={k}>{d.items.find((i) => i.kind === k)?.kindText ?? k} ({d.counts[k]})</option>)}
          </select>
          {d.routine > 0 && <label class="check"><input type="checkbox" checked={routine} onChange={() => { setRoutine(!routine); setLimit(PAGE); }} /> Show {d.routine} routine technical documents</label>}
          <span class="muted small">{list.length} shown</span>
        </div>
      )}
      {list.length === 0 ? <p class="muted">No {d.items.length ? 'matching ' : ''}actions in the last {d.days} days.</p> : (
        <ul class="timeline">{list.slice(0, limit).map((it) => <ExecRow key={it.id} it={it} />)}</ul>
      )}
      {list.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, list.length - limit)} more</button>}
      {d.notes.map((n) => <p class="muted small" key={n}>{n}</p>)}
      {d.error && <p class="error small">Last update failed ({d.error}); showing the previous list.</p>}
      <p class="muted small">
        Since {fmtDate(d.since)}. Source: Federal Register — <Searches s={d.searches} />
        {d.agencyUrl && <> · <a href={d.agencyUrl} target="_blank" rel="noopener">agency page</a></>}
        {' '}· <a href={dataUrl(`executive/${id}.json`)} target="_blank" rel="noopener">data file</a>.
        {' '}“Routine” = titles listed in config/pipeline.yaml (e.g. single-aircraft airworthiness directives).
      </p>
    </>
  );
}

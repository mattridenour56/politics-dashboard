import { GUARDS_URL } from '../config';
import { useCore } from '../context';
import { dataUrl, useHeld, useRunLog } from '../data';
import { AboutNav } from '../components/AboutNav';
import { ago, fmtDate, fmtDateTime } from '../format';
import { memberHref } from '../router';
import { needsAttention, sourceHealth, taskHealth, type Health } from '../status';
import type { TaskRun } from '../types';

const WORD: Record<Health, string> = { ok: '✓ Working', late: '! Late', problem: '✗ Problem', waiting: '– Not run yet' };
const RUNS = 10;

const COUNT_TEXT: Record<string, [string, string]> = {
  synopses: ['news summary', 'news summaries'], articlesRead: ['article read', 'articles read'], people: ['person covered', 'people covered'],
  today: ['Today in Congress note', 'Today in Congress notes'], promises: ['promise recorded', 'promises recorded'],
  promisesAdded: ['promise added', 'promises added'], firstTime: ['first-time review', 'first-time reviews'],
  noSpecificPromises: ['member with no specific promises', 'members with no specific promises'],
};
const counts = (r: TaskRun) => Object.entries(r.counts)
  .map(([k, n]) => `${n} ${COUNT_TEXT[k]?.[n === 1 ? 0 : 1] ?? k.replace(/([A-Z])/g, ' $1').toLowerCase()}`).join(', ');

export function StatusPage() {
  const { meta } = useCore();
  const log = useRunLog();
  const held = useHeld();
  if (log.state === 'loading' || held.state === 'loading') return <p class="muted">Loading…</p>;
  const runs = log.state === 'ready' ? log.data.runs : [];
  const sources = sourceHealth(meta);
  const tasks = taskHealth(log.state === 'ready' ? log.data : null);
  const heldFiles = held.state === 'ready' ? held.data.held : [];
  const bad = [...sources, ...tasks].filter((x) => needsAttention(x.health));
  const total = bad.length + (heldFiles.length ? 1 : 0);

  return (
    <article class="doc wide">
      <AboutNav page="status" />
      <h1>Status</h1>
      <p class={`banner ${total ? 'banner-warn' : 'banner-ok'}`}>
        {total === 0 ? <><strong>Everything is up to date.</strong> Every source and task that is due has run.</>
          : <><strong>{total === 1 ? '1 thing needs' : `${total} things need`} attention:</strong>{' '}
            {[...bad.map((b) => b.rule.label), ...(heldFiles.length ? ['files held back'] : [])].join(', ')}. The rest of the site is not affected.</>}
      </p>

      <h2>Data sources</h2>
      <p class="muted">These run by themselves. If one fails or brings back suspiciously little, the site keeps showing the last good data.</p>
      {!meta ? <p class="note">The status file could not be loaded, so nothing can be said about the data sources right now.</p> : (
        <div class="table-wrap" tabIndex={0} role="region" aria-label="Data sources">
          <table class="status stack-table">
            <thead><tr><th>Source</th><th>State</th><th>Last worked</th><th>Runs</th></tr></thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id}>
                  <td><strong>{s.rule.label}</strong><div class="muted small">{s.rule.what}</div></td>
                  <td>
                    <span class={`health health-${s.health}`}>{WORD[s.health]}</span>
                    {s.health !== 'ok' && s.health !== 'waiting' && <div class="small">{s.text}</div>}
                    {s.notes.length > 0 && (
                      <details class="small">
                        <summary>{s.notes.length} technical note{s.notes.length > 1 ? 's' : ''}</summary>
                        <ul class="notes">{s.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
                      </details>
                    )}
                  </td>
                  <td data-label="Last worked"><a href={dataUrl('meta.json')} target="_blank" rel="noopener">{fmtDateTime(s.last)}</a> <span class="muted small">{s.last && ago(s.last)}</span></td>
                  <td data-label="Runs" class="small">{s.rule.schedule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h2>Claude tasks</h2>
      <p class="muted">
        Three scheduled tasks use Claude, an AI model, to read and write what a program cannot. Each adds a line to its log when it finishes,
        so a run that broke off shows up here as “late”.
      </p>
      {log.state === 'error' && <p class="note">The task log could not be loaded ({log.message}).</p>}
      <div class="table-wrap" tabIndex={0} role="region" aria-label="Claude tasks">
        <table class="status stack-table">
          <thead><tr><th>Task</th><th>State</th><th>Last finished</th><th>Runs</th></tr></thead>
          <tbody>
            {tasks.map((t) => (
              <tr key={t.id}>
                <td><strong>{t.rule.label}</strong><div class="muted small">{t.rule.what}</div></td>
                <td>
                  <span class={`health health-${t.health}`}>{t.health === 'waiting' ? `– First run ${fmtDate(t.rule.first_due)}` : WORD[t.health]}</span>
                  {t.health === 'late' && <div class="small">{t.text}</div>}
                  {t.last && <div class="muted small">{counts(t.last)}{t.last.problems.length > 0 && `; ${t.last.problems.length} note${t.last.problems.length > 1 ? 's' : ''} logged (below)`}</div>}
                </td>
                <td data-label="Last finished">{t.last ? <><a href={dataUrl('ai/runlog.json')} target="_blank" rel="noopener">{fmtDateTime(t.last.finished)}</a> <span class="muted small">{ago(t.last.finished)}</span></> : '—'}</td>
                <td data-label="Runs" class="small">{t.rule.schedule}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>Held back from the site</h2>
      {held.state === 'error' ? <p class="muted">No list is available for this copy of the site.</p>
        : heldFiles.length === 0 ? <p class="muted">Nothing. Every file Claude wrote passed its checks when the site was last published ({fmtDateTime(held.data.generated)}).</p> : (
          <ul>
            {heldFiles.map((h) => <li key={h.file}><span class="mono">{h.file}</span>: {h.reasons.join(' ')}</li>)}
          </ul>
        )}

      <h2>What the tasks logged</h2>
      <p class="muted">The last {Math.min(RUNS, runs.length)} runs, newest first, with the problems each one wrote down.</p>
      {[...runs].reverse().slice(0, RUNS).map((r) => <Run key={r.task + r.started} r={r} />)}
      <p class="muted small">
        Files: <a href={dataUrl('meta.json')} target="_blank" rel="noopener">meta.json</a>, <a href={dataUrl('ai/runlog.json')} target="_blank" rel="noopener">runlog.json</a>.
        {' '}What counts as late or suspicious: <a href={GUARDS_URL} target="_blank" rel="noopener">config/guards.yaml</a>.
      </p>
    </article>
  );
}

function Run({ r }: { r: TaskRun }) {
  const { byId } = useCore();
  const label = r.task === 'hand-test' ? 'Test run by hand' : taskHealth(null).find((t) => t.id === r.task)?.rule.label ?? r.task;
  return (
    <section class="run">
      <h3>{label} <span class="muted">· {fmtDate(r.date)}</span></h3>
      {Object.keys(r.counts).length > 0 && <p class="small">{counts(r)}.</p>}
      {r.people.length > 0 && (
        <p class="small">Covered: {r.people.map((id, i) => <>{i > 0 && ', '}{byId.get(id) ? <a href={memberHref(id)}>{byId.get(id)!.name}</a> : id}</>)}.</p>
      )}
      {r.problems.length === 0 ? <p class="muted small">No problems logged.</p> : <ul class="small">{r.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>}
    </section>
  );
}

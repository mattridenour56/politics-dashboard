import { GUARDS, type SourceRule, type TaskRule } from './config';
import type { MetaFile, RunLogFile, TaskRun } from './types';

/** How a data source or Claude task is doing, judged against config/guards.yaml by the visitor's clock. */
export type Health = 'ok' | 'late' | 'problem' | 'waiting';

export interface SourceHealth { id: string; rule: SourceRule; health: Health; text: string; last: string | null; notes: string[] }
export interface TaskHealth { id: string; rule: TaskRule; health: Health; text: string; last: TaskRun | null }

const hoursSince = (iso: string) => (Date.now() - new Date(iso).getTime()) / 3.6e6;
const span = (h: number) => (h % 24 === 0 && h >= 48 ? `${h / 24} days` : `${h} hours`);

export function sourceHealth(meta: MetaFile | null): SourceHealth[] {
  return Object.entries(GUARDS.sources).map(([id, rule]) => {
    const s = meta?.sources[id];
    const row = { id, rule, last: s?.lastSuccess ?? null, notes: s?.warnings ?? [] };
    if (!s) return { ...row, health: 'waiting', text: 'Has not run yet.' };
    if (s.held) return { ...row, health: 'problem', text: 'The newest data looked wrong, so the site is showing the older data.', notes: [s.error ?? '', ...row.notes].filter(Boolean) };
    if (s.status !== 'ok') return { ...row, health: 'problem', text: 'The last run failed, so the site is showing older data.', notes: [s.error ?? '', ...row.notes].filter(Boolean) };
    if (s.items != null && s.items < (rule.min_items ?? 0)) return { ...row, health: 'problem', text: 'The last run brought back nothing new, so the site is showing older data.' };
    if (!s.lastSuccess || hoursSince(s.lastSuccess) > rule.max_age_hours) return { ...row, health: 'late', text: `Late: no successful run in the last ${span(rule.max_age_hours)}.` };
    return { ...row, health: 'ok', text: 'Working.' };
  });
}

export function taskHealth(log: RunLogFile | null): TaskHealth[] {
  const today = new Date().toISOString().slice(0, 10);
  return Object.entries(GUARDS.tasks).map(([id, rule]) => {
    const last = [...(log?.runs ?? [])].reverse().find((r) => r.task === id) ?? null;
    if (!last) {
      return rule.first_due && today <= rule.first_due
        ? { id, rule, last, health: 'waiting', text: 'Not due yet.' }
        : { id, rule, last, health: 'late', text: 'Late: no finished run on record.' };
    }
    if (hoursSince(last.finished) > rule.max_age_hours) return { id, rule, last, health: 'late', text: `Late: no finished run in the last ${span(rule.max_age_hours)}.` };
    return { id, rule, last, health: 'ok', text: 'Finished.' };
  });
}

export const needsAttention = (h: Health) => h === 'late' || h === 'problem';

import { SCORING } from './config';
import type { RollCall, VotesFile } from './types';

/** Helpers over data/votes/{chamber}-{congress}.json. See docs/DATA.md. */

const indexCache = new WeakMap<VotesFile, Map<string, number>>();

function memberIndex(f: VotesFile): Map<string, number> {
  let m = indexCache.get(f);
  if (!m) {
    m = new Map(f.members.map((x, i) => [x.id, i]));
    indexCache.set(f, m);
  }
  return m;
}

/** Vote code for one member on one roll call: Y N P V O, or "." if not a member then. */
export function position(f: VotesFile, v: RollCall, id: string): string {
  const i = memberIndex(f).get(id);
  if (i == null) return '.';
  return v.positions[i] ?? '.';
}

export const POSITION_TEXT: Record<string, string> = {
  Y: 'Yea', N: 'Nay', P: 'Present', V: 'Not voting', O: 'Other', '.': 'Not a member then',
};

const daysAgo = (days: number) => {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
};

export interface Cohesion {
  pct: number | null;          // null = not enough data
  votesUsed: number;
  unanimous: number;           // roll calls where every voting member agreed
  window: string;              // first date counted
  minVotes: number;
  minMembers: number;
}

/** First day the cohesion measure counts. */
export const cohesionSince = () => daysAgo(SCORING.dashboard.cohesion.window_days);

/** "How often the group votes together": average share siding with the group's own majority. */
export function cohesion(files: VotesFile[], members: string[]): Cohesion {
  const cfg = SCORING.dashboard.cohesion;
  const since = cohesionSince();
  let sum = 0, used = 0, unanimous = 0;
  for (const f of files) {
    const idx = members.map((m) => memberIndex(f).get(m)).filter((i): i is number => i != null);
    if (idx.length < cfg.min_members_voting) continue;
    for (const v of f.votes) {
      if (v.date < since) continue;
      let y = 0, n = 0;
      for (const i of idx) {
        const c = v.positions[i];
        if (c === 'Y') y++;
        else if (c === 'N') n++;
      }
      if (y + n < cfg.min_members_voting) continue;
      sum += Math.max(y, n) / (y + n);
      used++;
      if (y === 0 || n === 0) unanimous++;
    }
  }
  return {
    pct: used >= cfg.min_votes ? (100 * sum) / used : null,
    votesUsed: used, unanimous, window: since, minVotes: cfg.min_votes, minMembers: cfg.min_members_voting,
  };
}

export interface Missed { id: string; missed: number; held: number; votes: RollCall[] }

/** Missed roll calls (Not voting) per member since a date, most first. */
export function missedSince(files: VotesFile[], since: string): Missed[] {
  const out = new Map<string, Missed>();
  for (const f of files) {
    for (const v of f.votes) {
      if (v.date < since) continue;
      f.members.forEach((m, i) => {
        const c = v.positions[i] ?? '.';
        if (c === '.') return;
        let r = out.get(m.id);
        if (!r) { r = { id: m.id, missed: 0, held: 0, votes: [] }; out.set(m.id, r); }
        r.held++;
        if (c === 'V') { r.missed++; r.votes.push(v); }
      });
    }
  }
  return [...out.values()].filter((r) => r.missed > 0).sort((a, b) => b.missed - a.missed || b.held - a.held);
}

/** Kind of roll call, read from its question (a plain fact, not a judgment). */
export function voteKind(question: string): string {
  const q = question.toLowerCase();
  if (q.includes('nomination')) return 'Nomination';
  if (q.includes('cloture')) return 'Cloture';
  if (q.includes('passage') || q.includes('pass') || q.includes('agreeing to the resolution') || q.includes('the resolution') || q.includes('joint resolution') || q.includes('concurrent resolution')) return 'Passage';
  if (q.includes('amendment')) return 'Amendment';
  if (q.includes('previous question') || q.includes('adjourn') || q.includes('motion') || q.includes('journal') || q.includes('table')) return 'Procedural';
  return 'Other';
}

export const isFinalPassage = (question: string) => /passage|agreeing to the resolution|on the (joint |concurrent )?resolution|override|conference report|concur/i.test(question);

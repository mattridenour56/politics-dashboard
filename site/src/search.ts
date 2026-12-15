import { SCORING, STATE_NAMES } from './config';
import type { GroupsFile, IndexPerson } from './types';

/** Fuzzy people search over name, state, district, committee and caucus. */

export interface SearchDoc {
  person: IndexPerson;
  name: string[];      // words of the name (lower case, accents removed)
  other: string[];     // state, district, committees, caucuses, role
  full: string;        // everything, for substring matches
}

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const words = (s: string) => fold(s).split(/[^a-z0-9]+/).filter(Boolean);

export function buildDocs(people: IndexPerson[], groups: GroupsFile | null): SearchDoc[] {
  const extra = new Map<string, string[]>();
  const add = (id: string, text: string) => {
    const a = extra.get(id) ?? [];
    a.push(text);
    extra.set(id, a);
  };
  if (groups) {
    for (const c of groups.committees) {
      for (const m of c.members) add(m, c.name.replace(/^(House|Senate|Joint) Committee on /, ''));
    }
    for (const c of groups.caucuses) for (const m of c.members) add(m, `${c.name} ${c.id}`);
  }
  return people.map((p) => {
    const other = [
      p.role,
      p.state ?? '',
      p.state ? STATE_NAMES[p.state] ?? '' : '',
      p.state && p.district != null ? `${p.state}-${p.district} ${p.state}${p.district}` : '',
      p.party === 'D' ? 'democrat' : p.party === 'R' ? 'republican' : p.party === 'I' ? 'independent' : '',
      ...(extra.get(p.id) ?? []),
    ].join(' ');
    return { person: p, name: words(p.name), other: words(other), full: fold(`${p.name} ${other}`) };
  });
}

/** Edit distance with swaps (optimal string alignment), stopping early above 1. */
function osa(a: string, b: string): number {
  const m = a.length, n = b.length;
  if (Math.abs(m - n) > 1) return 2;
  const d: number[][] = Array.from({ length: m + 1 }, (_, i) => [i, ...new Array(n).fill(0)]);
  for (let j = 1; j <= n; j++) d[0][j] = j;
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[m][n];
}

/** True when the query word is one typo away from the start of word b. */
function nearPrefix(a: string, b: string): boolean {
  if (a.length < SCORING.dashboard.search_typo_min_length) return false;
  for (const len of [a.length - 1, a.length, a.length + 1]) {
    if (len <= b.length && osa(a, b.slice(0, len)) <= 1) return true;
  }
  return false;
}

/** Score one query word against a document; 0 = no match. */
function wordScore(q: string, d: SearchDoc): number {
  let best = 0;
  for (const w of d.name) {
    if (w === q) best = Math.max(best, 10);
    else if (w.startsWith(q)) best = Math.max(best, 8);
    else if (nearPrefix(q, w)) best = Math.max(best, 5);
  }
  if (best) return best;
  for (const w of d.other) {
    if (w === q) best = Math.max(best, 6);
    else if (q.length >= 3 && w.startsWith(q)) best = Math.max(best, 4);
    else if (nearPrefix(q, w)) best = Math.max(best, 2);
  }
  if (best) return best;
  return q.length >= 3 && d.full.includes(q) ? 1 : 0;
}

/** All matching docs, best first. Every query word must match something. */
export function search(docs: SearchDoc[], query: string): SearchDoc[] {
  const qs = words(query);
  if (!qs.length) return docs;
  const scored: { d: SearchDoc; s: number }[] = [];
  for (const d of docs) {
    let total = 0;
    for (const q of qs) {
      const s = wordScore(q, d);
      if (!s) { total = 0; break; }
      total += s;
    }
    if (total) scored.push({ d, s: total });
  }
  scored.sort((a, b) => b.s - a.s);
  return scored.map((x) => x.d);
}

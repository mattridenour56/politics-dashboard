import type { IndexPerson } from './types';

export const PARTY_NAME: Record<string, string> = { D: 'Democrat', R: 'Republican', I: 'Independent' };
export const PARTY_PLURAL: Record<string, string> = { D: 'Democrats', R: 'Republicans', I: 'Independents' };

export function seat(p: { chamber: string; state: string | null; district: number | null }): string {
  if (!p.state) return '';
  if (p.chamber === 'house') return p.district == null ? p.state : p.district === 0 ? `${p.state} at-large` : `${p.state}-${p.district}`;
  return p.state;
}

export const shortRole = (p: IndexPerson) =>
  p.chamber === 'senate' ? 'Sen.' : p.chamber === 'house' ? (p.role === 'Representative' ? 'Rep.' : p.role) : p.role;

export const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

export const fmtDateTime = (iso: string | null | undefined) => {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
};

export const ago = (iso: string | null | undefined) => {
  if (!iso) return 'never';
  const h = (Date.now() - new Date(iso).getTime()) / 3.6e6;
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min ago`;
  if (h < 48) return `${Math.round(h)} h ago`;
  return `${Math.round(h / 24)} days ago`;
};

export const STAGE_TEXT: Record<string, string> = {
  introduced: 'Introduced', committee_action: 'Committee action', reported: 'Reported from committee',
  passed_one_chamber: 'Passed one chamber', passed_both: 'Passed both chambers', became_law: 'Became law',
};

export const round = (v: number | null | undefined) => (v == null ? null : Math.round(v));

/** $12.3M / $450K / $900 for tables. */
export const money = (v: number | null | undefined) => {
  if (v == null) return '—';
  const a = Math.abs(v), sign = v < 0 ? '−' : '';
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(a >= 1e7 ? 1 : 2)}M`;
  if (a >= 1e3) return `${sign}$${Math.round(a / 1e3)}K`;
  return `${sign}$${Math.round(a)}`;
};
export const moneyFull = (v: number | null | undefined) =>
  v == null ? '—' : v.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });

export const ordinal = (n: number) => {
  const teen = n % 100 >= 10 && n % 100 <= 20;
  return `${n}${teen ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th'}`;
};

/** A new Congress starts on January 3 of every odd year. */
export const congressStart = (congress: number) => `${1789 + (congress - 1) * 2}-01-03`;
export const congressOn = (d: Date) => {
  const day = d.toISOString().slice(0, 10);
  const year = Number(day.slice(0, 4));
  return Math.floor(((day < `${year}-01-03` ? year - 1 : year) - 1789) / 2) + 1;
};

/** Plain name for a roll-call id: "h119-1-52" -> "House roll call 52, 2025". */
export const rollCallName = (id: string) => {
  const m = /^([hs])(\d+)-([12])-(\d+)$/.exec(id);
  return m ? `${m[1] === 'h' ? 'House' : 'Senate'} roll call ${m[4]}, ${1788 + (Number(m[2]) - 1) * 2 + Number(m[3])}` : id;
};

import { SCORING, STATE_NAMES } from './config';
import type { Core } from './data';
import { PARTY_PLURAL } from './format';
import type { Settings } from './store';
import type { MeterKey } from './types';

export type GroupKind = 'party' | 'caucus' | 'state' | 'committee' | 'custom';

export interface ResolvedGroup {
  kind: GroupKind;
  id: string;
  name: string;
  members: string[];       // only people in the current index
  source: string | null;
  note?: string;
  asOf?: string | null;    // caucuses: when the roster was last checked
  leaders?: { id: string; title: string }[];
}

export const KIND_LABEL: Record<GroupKind, string> = {
  party: 'Party', caucus: 'Caucus', state: 'State delegation', committee: 'Committee', custom: 'My group',
};

export function resolveGroup(core: Core, settings: Settings, kind: string, id: string): ResolvedGroup | null {
  const g = core.groups;
  const keep = (ids: string[]) => ids.filter((x) => core.byId.has(x));
  switch (kind) {
    case 'party': {
      const p = g?.parties.find((x) => x.id === id);
      const members = p ? p.members : core.index.people.filter((x) => x.party === id && x.chamber !== 'executive').map((x) => x.id);
      return { kind, id, name: p?.name ?? PARTY_PLURAL[id] ?? id, members: keep(members), source: g?.sources?.roster ?? null, note: 'Members of Congress only.' };
    }
    case 'caucus': {
      const c = g?.caucuses.find((x) => x.id === id);
      if (!c) return null;
      return { kind, id, name: c.name, members: keep(c.members), source: c.source, asOf: c.asOf,
        note: c.members.length ? (c.asOf ? `Roster as of ${c.asOf}.` : undefined) : 'No roster recorded for this caucus yet.' };
    }
    case 'state': {
      const s = g?.states.find((x) => x.id === id);
      const members = s ? [...s.senate, ...s.house] : core.index.people.filter((x) => x.state === id).map((x) => x.id);
      return { kind, id, name: `${s?.name ?? STATE_NAMES[id] ?? id} delegation`, members: keep(members), source: g?.sources?.roster ?? null };
    }
    case 'committee': {
      const c = g?.committees.find((x) => x.id === id);
      if (!c) return null;
      return { kind, id, name: c.name, members: keep(c.members), source: c.url ?? g?.sources?.committees ?? null, leaders: c.leaders };
    }
    case 'custom': {
      const c = settings.customGroups.find((x) => x.id === id);
      if (!c) return null;
      return { kind, id, name: c.name, members: keep(c.members), source: null, note: 'Your own group, saved in this browser.' };
    }
  }
  return null;
}

export interface GroupAverage { avg: number | null; values: number[]; of: number }

/** Average of a meter over the group's members that have a score. */
export function groupAverage(core: Core, members: string[], key: MeterKey): GroupAverage {
  const values = members.map((m) => core.meters?.members[m]?.[key]).filter((x): x is number => x != null);
  const avg = values.length >= SCORING.dashboard.group_average_min_members ? values.reduce((a, b) => a + b, 0) / values.length : null;
  return { avg, values, of: members.length };
}

/** "kind:id" item keys used by the compare page; bare ids are people. */
export const groupKey = (kind: string, id: string) => `${kind}:${id}`;

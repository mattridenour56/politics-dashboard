import { SCORING } from './config';
import type { MeterKey } from './types';

export interface MeterDef {
  key: MeterKey;
  label: string;
  short: string;        // column header
  about: string;        // one plain sentence
  neutral?: boolean;    // a fact, not good or bad (no green/red)
  yamlKey: string;      // section in config/scoring.yaml
  pending?: string;     // why there is no data yet
}

export const METERS: MeterDef[] = [
  { key: 'attendance', label: 'Attendance', short: 'Attend.', yamlKey: 'attendance',
    about: 'Share of roll-call votes the member cast while in office.' },
  { key: 'partyLine', label: 'Party-line voting', short: 'Party line', yamlKey: 'party_line', neutral: true,
    about: 'How often they vote with their party on votes that split the parties. A fact, not good or bad.' },
  { key: 'effectiveness', label: 'Legislative effectiveness', short: 'Effective.', yamlKey: 'effectiveness',
    about: 'How far the bills they sponsor get (committee, floor, law).' },
  { key: 'bipartisanship', label: 'Bipartisanship', short: 'Bipartisan', yamlKey: 'bipartisanship',
    about: 'How much they cosponsor with the other party.' },
  { key: 'donorSources', label: 'Donor sources', short: 'Donors', yamlKey: 'donor_sources',
    about: 'Small-dollar and home-state money score higher; PAC and out-of-state money lower. Data: FEC, refreshed weekly.' },
  { key: 'promiseAdherence', label: 'Promise adherence', short: 'Promises', yamlKey: 'promise_adherence',
    about: 'Average progress on their specific campaign promises (from archived campaign sites), reviewed about once a month. Open “Campaign promises” below for each one.' },
];

export const METER_BY_KEY = Object.fromEntries(METERS.map((m) => [m.key, m])) as Record<MeterKey, MeterDef>;

export type Band = 'good' | 'fair' | 'poor';
export const bandOf = (score: number): Band =>
  score >= SCORING.bands.good ? 'good' : score >= SCORING.bands.fair ? 'fair' : 'poor';
export const BAND_TEXT: Record<Band, string> = { good: 'high', fair: 'middle', poor: 'low' };

export const yamlAnchor = (def: MeterDef) => `config/scoring.yaml → ${def.yamlKey}`;

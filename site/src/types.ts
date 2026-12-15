/** Shapes of the JSON files under data/. Documented in docs/DATA.md. */

export type Chamber = 'house' | 'senate' | 'executive';

export interface IndexPerson {
  id: string;
  name: string;
  role: string;
  party: string | null;
  state: string | null;
  district: number | null;
  chamber: Chamber;
  photo: string | null;
  caucuses: string[];
}

export interface IndexFile {
  generated: string;
  sample?: boolean;
  people: IndexPerson[];
}

export type MeterKey = 'attendance' | 'partyLine' | 'effectiveness' | 'bipartisanship' | 'donorSources' | 'promiseAdherence';

export interface MetersFile {
  generated: string;
  congress: number;
  config: string;
  members: Record<string, Partial<Record<MeterKey, number | null>>>;
}

export interface MeterDetail {
  score: number | null;
  band: 'good' | 'fair' | 'poor' | null;
  explanation: string;
  inputs: Record<string, unknown>;
  enoughData: boolean;
}

export interface RollCallRef {
  id: string;
  time: string;
  question: string;
  bill: string | null;
  result: string;
  source: string;
}

export interface TodayChamber {
  inSession: boolean | null;
  votesToday: number;
  floorActions?: number;
  note?: string | null;
  source?: string;
  proForma?: boolean;
  rollCalls?: RollCallRef[];
}

export interface TodayFile {
  generated: string;
  date: string;
  chambers: { house: TodayChamber; senate: TodayChamber };
  members: Record<string, boolean | null>;
}

export interface MetaSource {
  status: 'ok' | 'error';
  lastAttempt: string | null;
  lastSuccess: string | null;
  items: number | null;
  warnings: string[];
  error: string | null;
}

export interface MetaFile {
  lastRun: string;
  sources: Record<string, MetaSource>;
}

export interface Caucus {
  id: string;
  name: string;
  kind: 'ideological' | 'issue';
  chamber: string | null;
  lean: string | null;
  source: string | null;
  asOf: string | null;
  members: string[];
}

export interface Committee {
  id: string;
  name: string;
  chamber: string;
  url: string | null;
  members: string[];
  leaders: { id: string; title: string }[];
  subcommittees: { id: string; name: string; members: string[]; leaders: { id: string; title: string }[] }[];
}

export interface GroupsFile {
  generated: string;
  sources: Record<string, string>;
  parties: { id: string; name: string; members: string[] }[];
  caucuses: Caucus[];
  states: { id: string; name: string; senate: string[]; house: string[] }[];
  committees: Committee[];
  executive: string[];
}

export interface FloorVoteRef {
  id: string;
  chamber: 'house' | 'senate';
  date: string;
  question: string;
  result: string;
  source: string;
}

export interface MajorBill {
  id: string;
  label: string;
  title: string;
  url: string;
  reasons: string[];
  stage: string;
  policyArea: string | null;
  introduced: string;
  latestAction: { date: string; text: string } | null;
  sponsor: string | null;
  sponsorParty: string | null;
  cosponsorCount: number | null;
  cosponsorParties: Record<string, number>;
  floorVotes: FloorVoteRef[];
  newsMentions: number | null;
}

export interface MajorBillsFile {
  generated: string;
  congress: number;
  config: string;
  rules: Record<string, unknown>;
  notes?: string[];
  bills: MajorBill[];
}

export interface Tally { yea: number; nay: number; present: number; notVoting: number; other: number }

export interface RollCall {
  id: string;
  session: number;
  roll: number;
  date: string;
  time: string | null;
  question: string;
  type: string;
  result: string;
  description: string | null;
  document: string | null;
  bill: { id: string; label: string; url: string } | null;
  totals: Tally;
  byParty: Record<string, Tally>;
  source: string;
  positions: string;
}

export interface VotesFile {
  generated: string;
  chamber: 'house' | 'senate';
  congress: number;
  codes: Record<string, string>;
  members: { id: string; name: string; party: string; state: string }[];
  votes: RollCall[];
}

export interface PersonVote {
  id: string;
  date: string;
  question: string;
  description: string | null;
  bill: { id: string; label: string; url: string } | null;
  result: string;
  position: string;
  positionText: string;
  source: string;
}

export interface SponsoredBill {
  id: string;
  label: string;
  title: string;
  introduced: string;
  policyArea?: string | null;
  stage: string;
  cosponsors?: number | null;
  cosponsorParties?: Record<string, number>;
  sponsor?: string;
  sponsorParty?: string;
  latestAction?: { date: string; text: string } | null;
  url: string;
}

export interface Person {
  id: string;
  generated: string;
  name: string;
  first?: string;
  last?: string;
  nickname?: string | null;
  role: string;
  chamber: Chamber;
  party: string | null;
  partyFull?: string | null;
  caucusWith?: string | null;
  state: string | null;
  stateName?: string | null;
  district: number | null;
  senateClass?: number | null;
  stateRank?: string | null;
  photo: string | null;
  department?: string;
  term?: { start: string | null; end: string | null };
  servingSince?: { congress: string | null; thisChamber: string | null };
  leadership?: { title: string; chamber: string; start: string; end: string | null }[];
  contact?: {
    office?: string | null;
    address?: string | null;
    phone?: string | null;
    website?: string | null;
    contactForm?: string | null;
    rss?: string | null;
  };
  social?: Record<string, { handle?: string; url: string | null }>;
  districtOffices?: { city?: string; state?: string; phone?: string; address?: string }[];
  committees?: {
    id: string; name: string; chamber: string; url: string | null; title: string | null;
    rank: number | null; side: string;
    subcommittees: { id: string; name: string; title: string | null }[];
  }[];
  caucuses?: { id: string; name: string; source: string | null }[];
  links?: Record<string, string | string[] | null>;
  sources?: Record<string, string>;
  federalRegister?: { agency: string | null; agencyUrl: string | null; president: string | null; presidentUrl: string | null };
  verify?: boolean;
  verifyNote?: string | null;
  notes?: string[];
  votes?: {
    congress: number; chamber: string; held: number; cast: number; missed: number; present: number;
    partyLinePct: number | null; note: string; recent: PersonVote[]; source: string;
  } | null;
  legislation?: {
    congress: number; sponsoredCount: number; cosponsoredCount: number;
    sponsored: SponsoredBill[]; cosponsored: SponsoredBill[]; note: string | null; source: string;
  } | null;
  meters?: (Partial<Record<MeterKey, MeterDetail>> & { computed?: string; config?: string; configVersion?: number }) | null;
}

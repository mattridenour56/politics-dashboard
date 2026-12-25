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
  /** Weekly money summary (Phase 4); null = no FEC totals; missing = not fetched yet. */
  money?: { cycle: number; raised: number | null; small: number | null; home: number | null; pac: number | null } | null;
}

export interface IndexFile {
  generated: string;
  sample?: boolean;
  /** The Congress the roster is for. Can lag for a few days after a new one begins. */
  congress?: number;
  people: IndexPerson[];
}

export type MeterKey = 'attendance' | 'partyLine' | 'effectiveness' | 'bipartisanship' | 'donorSources' | 'promiseAdherence';

export interface MetersFile {
  generated: string;
  congress: number;
  config: string;
  /** Congresses whose vote files can be loaded, newest first. */
  voteFiles?: number[];
  effectivenessCongress?: number;
  members: Record<string, Partial<Record<MeterKey, number | null>>>;
}

/** former.json — members this site used to list who have left Congress. */
export interface FormerPerson extends Omit<IndexPerson, 'caucuses'> { lastSeen: string }
export interface FormerFile { about: string; people: FormerPerson[] }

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
  /** true = the last run's data was refused by config/guards.yaml and the older files were kept. */
  held?: boolean;
}

/** ai/runlog.json — one entry per finished Claude task run. */
export interface TaskRun {
  task: string; date: string; started: string; finished: string;
  people: string[]; counts: Record<string, number | string>; problems: string[];
}
export interface RunLogFile { generated: string; runs: TaskRun[] }

/** held.json — written when the site is published: Claude-written files that failed their checks. */
export interface HeldFile { generated: string; held: { file: string; reasons: string[] }[] }

/** home.json — the few rows the home page shows. */
export interface HomeFile {
  generated: string; congress: number;
  missed: { since: string; rollCalls?: number; members: { id: string; missed: number; held: number }[] } | null;
  major: { total: number; config: string; bills: Pick<MajorBill, 'id' | 'label' | 'title' | 'url' | 'stage' | 'latestAction'>[] } | null;
}

/** fairness.json — scores, promise statuses and coverage by party and chamber. */
export interface FairSpread { scored: number; small: boolean; median: number | null; average: number | null; low: number | null; high: number | null }
export interface FairGroup {
  id: string; chamber: 'all' | 'house' | 'senate'; party: string; members: number;
  meters: Record<MeterKey, FairSpread>;
  promises: { reviewed: number; small: boolean; outcomes: Record<string, number>; promises: number; byStatus: Record<string, number> };
  news: { withSummary: number; withStories: number; medianStories: number };
}
export interface FairCall {
  person: string; name: string; party: string | null; chamber: string | null; current: boolean;
  promises: { id: string; text: string; status: string; source: string }[];
  call: string; why: string; other: string; alternative: string | null; score: number | null; scoreOther: number | null; added: string; file: string;
}
export interface FairnessFile {
  generated: string; minGroup: number; config: string; callsConfig: string; groups: FairGroup[];
  /** Party holding each chamber, per Congress, newest first (null = neither, or not known). */
  control?: { congress: number; house: string | null; senate: string | null }[];
  flagged: { person: string; name: string; party: string | null; chamber: string; id: string; text: string; status: string; summary: string; date: string }[];
  calls: FairCall[];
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
  /** Where the news count came from (news/bills.json); null = not counted yet. */
  news?: { count: number; capped: boolean; checked: string; title: string | null; source: string } | null;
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
  /** The Congress before this one, in short. */
  previousCongress?: {
    congress: number;
    votes: { chamber: 'house' | 'senate'; held: number; cast: number; missed: number; present: number; partyLinePct: number | null; source: string } | null;
    sponsoredCount: number; cosponsoredCount: number; sponsored: SponsoredBill[]; source: string;
  };
  money?: {
    cycle: number | null; raised?: number | null; contributions?: number | null; smallDollarPct?: number | null;
    pacPct?: number | null; homeStatePct?: number | null; cashOnHand?: number | null; coverageEnd?: string | null;
    note?: string; notes?: string[]; source: string | null; committee?: { id: string; name: string; url: string } | null; fetched?: string;
  } | null;
  meters?: (Partial<Record<MeterKey, MeterDetail>> & { computed?: string; config?: string; configVersion?: number }) | null;
}

export interface MoneyEntity { id?: string; name: string; total: number | null; count?: number | null; kind?: string | null; url: string }

export interface MoneyCycle {
  cycle: number;
  totals: {
    receipts: number | null; contributions: number | null; individualItemized: number | null;
    individualUnitemized: number | null; pac: number | null; party: number | null;
    candidateSelfFunding: number | null; candidateContributions: number | null; candidateLoans: number | null;
    transfersFromAuthorized: number | null; otherReceipts: number | null; disbursements: number | null;
    cashOnHand: number | null; debts: number | null; coverageStart: string | null; coverageEnd: string | null;
    lastReport: string | null;
  } | null;
  bySize: { size: number; label: string; total: number | null; count: number | null }[] | null;
  byState: {
    itemizedTotal: number | null; homeState: string; home: number | null; outOfState: number | null; homePct: number | null;
    top: { state: string; total: number | null; count: number | null; url: string }[]; note: string;
  } | null;
  topEmployers: MoneyEntity[] | null;
  topCommittees: MoneyEntity[] | null;
  links: { committee: string; raising: string };
}

/** data/money/{id}.json, written weekly by the money step. See docs/DATA.md. */
export interface MoneyFile {
  id: string;
  fetched: string;
  generated: string;
  cycles: number[];
  homeState: string | null;
  candidate: { id: string; url: string } | null;
  committee: { id: string; name: string; url: string; lastFiled: string | null } | null;
  byCycle: Record<string, MoneyCycle>;
  outside: {
    leadershipPacs: { id: string; name: string; designation: string | null; url: string }[];
    independentExpenditures: Record<string, { support: number | null; oppose: number | null; topSupport: MoneyEntity[]; topOppose: MoneyEntity[]; url: string }>;
    note: string;
  } | null;
  summary: { cycle: number; raised: number | null; contributions: number | null; smallDollarPct: number | null; pacPct: number | null; homeStatePct: number | null; cashOnHand: number | null; coverageEnd: string | null; note: string } | null;
  notes: string[];
  sources: Record<string, string>;
}

/* ---------------- Phase 6: news, executive actions, issues, polls ---------------- */

export interface NewsItem {
  url: string;
  title: string;
  outlet: string | null;
  domain: string;
  date: string | null;
  video: boolean;
  found: ('gdelt' | 'google')[];
}

export interface NewsFile {
  id: string;
  name: string;
  generated: string;
  windowDays: number;
  searchDays: number;
  query: { name: string; gdelt: string; google: string };
  lastSearched: Partial<Record<'gdelt' | 'google', string>> | null;
  lastStatus: Partial<Record<'gdelt' | 'google', string>> | null;
  nextSearch: string;
  sources: { gdelt: string; googleNews: string; googleRss: string; config: string };
  footage: {
    cspanPerson: string | null;
    cspanSearch: string;
    floorVideo: { label: string; url: string } | null;
    floorDays: { date: string; url: string }[] | null;
    note: string | null;
  };
  synopsis: string;
  items: NewsItem[];
}

export interface AiLink { title: string; url: string; outlet?: string | null; date?: string | null; video?: boolean }

/** ai/news/{id}.json — written by the daily Claude task (docs/tasks/daily-news.md). */
export interface NewsSynopsis {
  id: string;
  name: string;
  generated: string;
  date: string;
  window: { from: string; to: string };
  synopsis: string;
  sources: AiLink[];
  footage: AiLink[];
  storiesRead: number;
  newestStory: string;
}

export interface ExecItem {
  id: string;
  kind: string;
  kindText: string;
  date: string | null;
  signed: string | null;
  number: string | null;
  title: string;
  action: string | null;
  abstract: string | null;
  significant: boolean | null;
  agencies: string[];
  effective: string | null;
  commentsClose: string | null;
  url: string;
  pdf: string | null;
  routine: boolean;
  source: 'federal_register' | 'press_rss';
}

export interface ExecSearch { label: string; url: string }

export interface ExecFile {
  id: string; name: string; title: string; department: string;
  generated: string; since: string; days: number;
  agency: string | null; agencyUrl: string | null;
  counts: Record<string, number>; routine: number;
  searches: ExecSearch[]; notes: string[]; error: string | null;
  items: ExecItem[];
}

export interface ExecSummaryFile {
  generated: string; since: string; days: number; source: string;
  kinds: Record<string, string>;
  people: { id: string; name: string; title: string; department: string; counts: Record<string, number>;
            total: number; routine: number; searches: ExecSearch[]; latest: ExecItem[]; stale?: boolean }[];
}

export interface IssueVote {
  id: string; chamber: 'house' | 'senate'; date: string; question: string; result: string;
  totals: Tally | null; byParty: Record<string, Tally> | null; source: string;
}

export interface IssueBill {
  id: string; label: string; title: string; popularTitle: string | null; url: string; stage: string;
  policyArea: string | null; introduced: string; latestAction: { date: string; text: string } | null;
  sponsor: string | null; sponsorParty: string | null; cosponsorCount: number | null;
  cosponsorParties: Record<string, number> | null; major: boolean; newsMentions: number | null;
  votes: IssueVote[]; voteCount: number;
}

export interface Issue {
  id: string; name: string; description: string | null; keywords: string[]; policyAreas: string[];
  proMeans?: string | null; conMeans?: string | null;   // direction labels from config/issues.yaml (pro_means / con_means)
  counts: { bills: number; major: number; withFloorVote: number; floorVotes: number; byStage: Record<string, number> };
  bills: IssueBill[];
}

export interface IssuesFile {
  generated: string; congress: number; config: string; about: string; polls: string; stages: string[];
  issues: Issue[];
}

/** ai/polls.json — written monthly by the Phase 7 Claude task (shape in docs/DATA.md). */
export interface Poll {
  id: string;
  issue: string;
  question: string;
  pollster: string;
  fieldDates: { start: string; end: string };
  published: string | null;
  sample: { size: number | null; population: string | null; marginOfError: number | null };
  results: { answer: string; pct: number }[];
  url: string;
  related: { bills: string[]; votes: string[]; note: string | null };
}

export interface PollsFile {
  generated: string;
  method: string;
  issues: Record<string, { summary: string | null; updated: string | null }>;
  polls: Poll[];
}

/* ---------------- Phase 7: Claude scheduled tasks (ai/*) and computed allies ---------------- */

export type PromiseStatus = 'kept' | 'making_progress' | 'no_visible_action' | 'moved_against' | 'broken';

export interface PromiseEvidence {
  kind: string; text: string; url: string; date: string | null; billId?: string; voteId?: string;
}

export interface PromiseProgress {
  date: string; baseline?: boolean; period: { from: string; to: string };
  status: PromiseStatus; summary: string; evidence: PromiseEvidence[];
}

export interface CampaignPromise {
  id: string; text: string; quote: string; source: string; snapshotDate: string;
  issue: string | null; topic: string; added: string;
  retired?: { date: string; reason: string };
  status: PromiseStatus; progress: PromiseProgress[];
}

/** ai/promises/{id}.json — written by the promise-rotation Claude task. */
export interface PromisesFile {
  id: string; name: string; generated: string; lastReview: string;
  status: 'ok' | 'no_campaign_site' | 'no_snapshots' | 'no_specific_promises';
  note: string | null;
  campaign: {
    election: string | null; office: string | null; site: string | null; siteSource: string | null; cdxQuery: string | null;
    snapshots: { page: string; url: string; date: string }[];
  };
  promises: CampaignPromise[];
}

/** ai/today.json — "Today in Congress" from the daily Claude task. */
export interface TodayAi {
  date: string; generated: string; covers: string; summary: string;
  items: { text: string; sources: AiLink[]; bills?: string[]; votes?: string[]; people?: string[] }[];
}

export interface IssueMapEntry { id: string; why: string; source: string; added: string; stance?: 'pro' | 'con'; proPosition?: 'Y' | 'N' }

/** ai/issue_map.json — monthly Claude task. */
export interface IssueMapFile {
  generated: string; month: string; about: string;
  issues: Record<string, { note?: string | null; bills: IssueMapEntry[]; votes: IssueMapEntry[]; caucuses: IssueMapEntry[] }>;
}

export interface Ally {
  id: string; score: number; agree: number; bothVoted: number; sharedBills: string[]; sharedCaucuses: string[]; why: string;
}

export interface AllyIssue {
  id: string; name: string; proMeans: string | null; conMeans: string | null;
  alignment: MeterDetail;
  activity: {
    votes: { id: string; position: 'Y' | 'N'; pro: boolean }[];
    bills: { id: string; stance: 'pro' | 'con' }[];
    caucuses: { id: string; stance: 'pro' | 'con' }[];
  };
  allies: Ally[];
}

/** allies/{id}.json — computed nightly by pipeline/allies.py. */
export interface AlliesFile {
  id: string; congress: number; config: string; issueMap: string; issueMapGenerated: string | null;
  issues: AllyIssue[];
}

/** allies/summary.json */
export interface AlliesSummary {
  generated: string; congress: number; config: string; issueMapGenerated: string | null; note?: string;
  issues: { id: string; name: string; proMeans: string | null; conMeans: string | null;
            counted: { votes: number; bills: number; caucuses: number };
            mapped: { votes: number; bills: number; caucuses: number };
            byParty: Record<string, { members: number; average: number }> }[];
  members: Record<string, Record<string, number | null>>;
}

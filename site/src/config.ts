/** Display knobs from config/scoring.yaml (baked in at build time by vite.config.ts). */
declare const __SCORING__: {
  bands: { good: number; fair: number };
  dashboard: {
    cohesion: { min_members_voting: number; min_votes: number; window_days: number };
    home_missed_votes_top_n: number;
    home_major_bills_n: number;
    compare_key_votes_n: number;
    search_max_results: number;
    search_typo_min_length: number;
    group_average_min_members: number;
  };
  promises: { labels: Record<string, string>; definitions: Record<string, string>; maxPerPerson: number; maxPerCampaign: number };
  rules: {
    attendance: { window_days: number; min_votes_held: number };
    party_line: { window_days: number };
    effectiveness: { stage_points: Record<string, number>; commemorative_weight: number; full_score_points_per_bill: number; previous_congress_days: number };
    bipartisanship: { target_share: number };
    donor_sources: { rewards: Record<string, number>; penalties: Record<string, number> };
    promise_adherence: { min_promises: number; status_points: Record<string, number>; stale_after_months: number; stale_points: number; new_term_grace_days: number };
    allies: { alignment: { weights: Record<string, number> } };
  };
};

/** Data-quality rules from config/guards.yaml (baked in the same way). */
export interface SourceRule { label: string; what: string; schedule: string; max_age_hours: number; min_items?: number }
export interface TaskRule { label: string; what: string; schedule: string; max_age_hours: number; first_due?: string }
declare const __GUARDS__: {
  news: { min_articles_read: number };
  sources: Record<string, SourceRule>;
  tasks: Record<string, TaskRule>;
};
export const GUARDS = __GUARDS__;

export const SCORING = __SCORING__;
export const REPO = 'https://github.com/mattridenour56/politics-dashboard';
export const SCORING_URL = `${REPO}/blob/main/config/scoring.yaml`;
export const GUARDS_URL = `${REPO}/blob/main/config/guards.yaml`;
export const ISSUES_URL = `${REPO}/blob/main/config/issues.yaml`;
export const DATA_DOCS = `${REPO}/blob/main/docs/DATA.md`;

export const STATE_NAMES: Record<string, string> = {
  AL: 'Alabama', AK: 'Alaska', AZ: 'Arizona', AR: 'Arkansas', CA: 'California', CO: 'Colorado',
  CT: 'Connecticut', DE: 'Delaware', FL: 'Florida', GA: 'Georgia', HI: 'Hawaii', ID: 'Idaho',
  IL: 'Illinois', IN: 'Indiana', IA: 'Iowa', KS: 'Kansas', KY: 'Kentucky', LA: 'Louisiana',
  ME: 'Maine', MD: 'Maryland', MA: 'Massachusetts', MI: 'Michigan', MN: 'Minnesota',
  MS: 'Mississippi', MO: 'Missouri', MT: 'Montana', NE: 'Nebraska', NV: 'Nevada',
  NH: 'New Hampshire', NJ: 'New Jersey', NM: 'New Mexico', NY: 'New York', NC: 'North Carolina',
  ND: 'North Dakota', OH: 'Ohio', OK: 'Oklahoma', OR: 'Oregon', PA: 'Pennsylvania',
  RI: 'Rhode Island', SC: 'South Carolina', SD: 'South Dakota', TN: 'Tennessee', TX: 'Texas',
  UT: 'Utah', VT: 'Vermont', VA: 'Virginia', WA: 'Washington', WV: 'West Virginia',
  WI: 'Wisconsin', WY: 'Wyoming', DC: 'District of Columbia', PR: 'Puerto Rico', GU: 'Guam',
  VI: 'U.S. Virgin Islands', AS: 'American Samoa', MP: 'Northern Mariana Islands',
};

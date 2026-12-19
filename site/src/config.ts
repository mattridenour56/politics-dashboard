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
  promises: { labels: Record<string, string>; definitions: Record<string, string> };
};

export const SCORING = __SCORING__;
export const REPO = 'https://github.com/mattridenour56/politics-dashboard';
export const SCORING_URL = `${REPO}/blob/main/config/scoring.yaml`;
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

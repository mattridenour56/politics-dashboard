/** One row per person in data/index.json. Shape documented in docs/DATA.md. */
export interface IndexPerson {
  id: string;
  name: string;
  role: string;           // Senator | Representative | Delegate | Resident Commissioner | cabinet title
  party: string | null;   // null for cabinet officials
  state: string | null;
  district: number | null;
  chamber: 'house' | 'senate' | 'executive';
  photo: string | null;
  caucuses: string[];
}

export interface IndexFile {
  generated: string;
  sample?: boolean;
  people: IndexPerson[];
}

/** data/meters.json: scores per member (null = not enough data). See docs/DATA.md. */
export interface MetersFile {
  generated: string;
  congress: number;
  config: string;
  members: Record<string, {
    attendance?: number | null;
    partyLine?: number | null;
    effectiveness?: number | null;
    bipartisanship?: number | null;
  }>;
}

export interface TodayChamber {
  inSession: boolean | null;
  votesToday: number;
  note?: string | null;
  source?: string;
}

/** data/today.json: in session today, and who voted today. See docs/DATA.md. */
export interface TodayFile {
  generated: string;
  date: string;
  chambers: { house: TodayChamber; senate: TodayChamber };
  members: Record<string, boolean | null>;
}

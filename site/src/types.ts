/** One row per person in data/index.json. Shape documented in docs/DATA.md. */
export interface IndexPerson {
  id: string;
  name: string;
  role: string;
  party: string;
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

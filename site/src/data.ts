import { useEffect, useState } from 'preact/hooks';
import type {
  ExecFile, ExecSummaryFile, GroupsFile, IndexFile, IndexPerson, IssuesFile, MajorBillsFile, MetaFile, MetersFile,
  NewsFile, NewsSynopsis, Person, PollsFile, TodayFile, VotesFile,
  AlliesFile, AlliesSummary, FairnessFile, HeldFile, HomeFile, IssueMapFile, PromisesFile, RunLogFile, TodayAi, FormerFile,
} from './types';
import { congressOn, congressStart } from './format';

/** Every data file is fetched once and kept in memory. */
const cache = new Map<string, Promise<unknown>>();

export function loadJson<T>(path: string): Promise<T> {
  let p = cache.get(path) as Promise<T> | undefined;
  if (!p) {
    p = fetch(`data/${path}`).then((r) => {
      if (!r.ok) throw new Error(r.status === 404 ? 'not published yet' : `HTTP ${r.status}`);
      return r.json() as Promise<T>;
    });
    p.catch(() => cache.delete(path));
    cache.set(path, p);
  }
  return p;
}

export type Loaded<T> =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'ready'; data: T };

/** React to one data file. Pass null to load nothing (e.g. a panel that is closed). */
export function useData<T>(path: string | null): Loaded<T> {
  const [s, setS] = useState<Loaded<T>>({ state: 'loading' });
  useEffect(() => {
    if (!path) return;
    let live = true;
    setS({ state: 'loading' });
    loadJson<T>(path).then(
      (data) => live && setS({ state: 'ready', data }),
      (e) => live && setS({ state: 'error', message: e instanceof Error ? e.message : String(e) }),
    );
    return () => { live = false; };
  }, [path]);
  return s;
}

export const ready = <T,>(l: Loaded<T>): T | null => (l.state === 'ready' ? l.data : null);

/** The small files every page shares. index.json is required; the rest are optional. */
export interface Core {
  index: IndexFile;
  byId: Map<string, IndexPerson>;
  meters: MetersFile | null;
  today: TodayFile | null;
  groups: GroupsFile | null;
  meta: MetaFile | null;
}

export const useIndex = () => useData<IndexFile>('index.json');
export const useMeters = () => useData<MetersFile>('meters.json');
export const useToday = () => useData<TodayFile>('today.json');
export const useGroups = () => useData<GroupsFile>('groups.json');
export const useMeta = () => useData<MetaFile>('meta.json');
export const useMajorBills = (on = true) => useData<MajorBillsFile>(on ? 'major_bills.json' : null);
export const usePerson = (id: string | null) => useData<Person>(id ? `people/${id}.json` : null);

/** The Congress the data on screen is for: the one the nightly run worked out, never a fixed number. */
export const currentCongress = (core: Pick<Core, 'meters'>) => core.meters?.congress ?? congressOn(new Date());
export const votesPath = (chamber: 'house' | 'senate', congress: number) => `votes/${chamber}-${congress}.json`;

/** Congresses whose votes fall in a look-back window that starts on `since` (YYYY-MM-DD), newest first. */
export function congressesSince(core: Pick<Core, 'meters'>, since: string): number[] {
  const now = currentCongress(core);
  return (core.meters?.voteFiles ?? [now]).filter((c) => c === now || congressStart(c + 1) > since);
}

/** Load vote files for some chambers and Congresses, newest Congress first. Null = load nothing. */
export function useVotes(chambers: ('house' | 'senate')[] | null, congresses: number[]): Loaded<VotesFile[]> {
  const key = chambers ? congresses.flatMap((n) => [...chambers].sort().map((c) => votesPath(c, n))).join(',') : null;
  const [s, setS] = useState<Loaded<VotesFile[]>>({ state: 'loading' });
  useEffect(() => {
    if (key == null) return;
    let live = true;
    setS({ state: 'loading' });
    Promise.all((key ? key.split(',') : []).map((p) => loadJson<VotesFile>(p))).then(
      (files) => live && setS({ state: 'ready', data: files }),
      (e) => live && setS({ state: 'error', message: e instanceof Error ? e.message : String(e) }),
    );
    return () => { live = false; };
  }, [key]);
  return s;
}

/** Source URL of a data file as published (for "source" links). */
export const dataUrl = (path: string) => `data/${path}`;

export const useNews = (id: string | null) => useData<NewsFile>(id ? `news/${id}.json` : null);
export const useNewsSynopsis = (id: string | null) => useData<NewsSynopsis>(id ? `ai/news/${id}.json` : null);
export const useExecFile = (id: string | null) => useData<ExecFile>(id ? `executive/${id}.json` : null);
export const useExecSummary = () => useData<ExecSummaryFile>('executive/summary.json');
export const useIssues = () => useData<IssuesFile>('issues.json');
export const usePolls = () => useData<PollsFile>('ai/polls.json');
export const usePromises = (id: string | null) => useData<PromisesFile>(id ? `ai/promises/${id}.json` : null);
export const useAllies = (id: string | null) => useData<AlliesFile>(id ? `allies/${id}.json` : null);
export const useAlliesSummary = (on = true) => useData<AlliesSummary>(on ? 'allies/summary.json' : null);
export const useIssueMap = (on = true) => useData<IssueMapFile>(on ? 'ai/issue_map.json' : null);
export const useTodayAi = () => useData<TodayAi>('ai/today.json');
export const useFormer = (on = true) => useData<FormerFile>(on ? 'former.json' : null);
export const useHome = () => useData<HomeFile>('home.json');
export const useFairness = () => useData<FairnessFile>('fairness.json');
export const useRunLog = () => useData<RunLogFile>('ai/runlog.json');
export const useHeld = (on = true) => useData<HeldFile>(on ? 'held.json' : null);

import { createContext } from 'preact';
import { useContext } from 'preact/hooks';
import type { Core } from './data';
import type { SearchDoc } from './search';

export const CoreContext = createContext<(Core & { docs: SearchDoc[] }) | null>(null);
export const useCore = () => useContext(CoreContext)!;

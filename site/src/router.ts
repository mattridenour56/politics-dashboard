import { useEffect, useState } from 'preact/hooks';

/** Hash-based routing so GitHub Pages deep links work: #/member/A000001 */
const read = () => location.hash.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);

export function useRoute(): string[] {
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const onHash = () => setParts(read());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  return parts;
}

export const go = (hash: string) => { location.hash = hash; };
export const memberHref = (id: string) => `#/member/${encodeURIComponent(id)}`;
export const groupHref = (kind: string, id: string) => `#/group/${kind}/${encodeURIComponent(id)}`;

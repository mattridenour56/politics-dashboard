import { useCore } from '../context';
import { ready, useFormer } from '../data';
import { PARTY_NAME } from '../format';
import { memberHref } from '../router';
import { getSettings, toggleWatch, useSettings } from '../store';

const PLACEHOLDER = 'placeholder-person.svg';

export function Photo({ src, alt, size = 40 }: { src: string | null; alt: string; size?: number }) {
  return (
    <img
      class="photo" src={src ?? PLACEHOLDER} alt={alt} width={size} height={Math.round(size * 1.22)}
      loading="lazy" decoding="async"
      onError={(e) => { const t = e.currentTarget; if (!t.src.endsWith(PLACEHOLDER)) t.src = PLACEHOLDER; }}
    />
  );
}

/** Party letter in a small tag: the letter itself carries the meaning, color only helps. */
export function PartyTag({ party }: { party: string | null }) {
  return (
    <span class={`party party-${(party ?? 'x').toLowerCase()}`} title={party ? PARTY_NAME[party] ?? party : 'No party'}>
      {party ?? '–'}
    </span>
  );
}

export function PinButton({ id, name }: { id: string; name: string }) {
  useSettings();
  const on = getSettings().watchlist.includes(id);
  return (
    <button type="button" class={`pin ${on ? 'pin-on' : ''}`} aria-pressed={on}
      title={on ? 'Remove from My watchlist' : 'Add to My watchlist'}
      aria-label={`${on ? 'Remove' : 'Add'} ${name} ${on ? 'from' : 'to'} My watchlist`}
      onClick={(e) => { e.stopPropagation(); e.preventDefault(); toggleWatch(id); }}>
      {on ? '★' : '☆'}
    </button>
  );
}

export function InDC({ voted, date }: { voted: boolean | null | undefined; date?: string }) {
  if (voted == null) return null;
  return voted
    ? <span class="badge badge-on" title={`Cast at least one vote on ${date}`}><span class="dot dot-on" aria-hidden="true" /> In DC today · voted</span>
    : <span class="badge badge-off" title={`Missed every roll call on ${date}`}><span class="dot dot-off" aria-hidden="true" /> Missed today's votes</span>;
}

export const Ext = ({ href, children, title }: { href: string | null | undefined; children: preact.ComponentChildren; title?: string }) =>
  href ? <a href={href} target="_blank" rel="noopener" title={title}>{children}</a> : <>{children}</>;

/** A member's name as a link, also for people who have left Congress (former.json). Falls back to the bare id. */
export function PersonLink({ id, tag }: { id: string; tag?: boolean }) {
  const now = useCore().byId.get(id);
  const former = ready(useFormer(!now))?.people.find((p) => p.id === id);
  const p = now ?? former;
  if (!p) return <span title="Not a current member">{id}</span>;
  return <>{tag && <><PartyTag party={p.party} /> </>}<a href={memberHref(id)}>{p.name}</a>{!now && <span class="muted small"> (left Congress)</span>}</>;
}

/** Dot strip: one dot per member score along a 0-100 line, with the average marked. */
export function DotStrip({ values, avg, label }: { values: number[]; avg: number | null; label: string }) {
  const w = 200, h = 22;
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} class="dotstrip" role="img"
      aria-label={`${label}: ${values.length} members, ${avg == null ? 'no average' : `average ${Math.round(avg)}`}`}>
      <line x1="4" x2={w - 4} y1={h / 2} y2={h / 2} class="ds-axis" />
      {values.map((v, i) => <circle key={i} cx={4 + ((w - 8) * v) / 100} cy={h / 2} r="3" class="ds-dot" />)}
      {avg != null && <line x1={4 + ((w - 8) * avg) / 100} x2={4 + ((w - 8) * avg) / 100} y1="2" y2={h - 2} class="ds-avg" />}
    </svg>
  );
}

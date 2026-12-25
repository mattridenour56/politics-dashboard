import type { ComponentChildren } from 'preact';
import { SCORING_URL } from '../config';
import { BAND_TEXT, bandOf, type MeterDef } from '../meters';
import type { MeterDetail } from '../types';
import { Popover } from './Popover';

/** The bar itself: 0-100 track, filled to the score, number always shown beside it. */
export function MeterBar({ score, neutral, size = 'md' }: { score: number | null; neutral?: boolean; size?: 'sm' | 'md' }) {
  if (score == null) return <span class={`meter-bar meter-${size} meter-none`}><span class="muted">not enough data</span></span>;
  const band = neutral ? 'neutral' : bandOf(score);
  const w = size === 'sm' ? 60 : 140;
  const h = size === 'sm' ? 6 : 8;
  return (
    <span class={`meter-bar meter-${size}`}>
      <svg width={w} height={h} preserveAspectRatio="none" viewBox={`0 0 ${w} ${h}`} aria-hidden="true" class="meter-svg">
        <rect width={w} height={h} rx={h / 2} class="meter-track" />
        <rect width={Math.max(h, (w * Math.min(100, Math.max(0, score))) / 100)} height={h} rx={h / 2} class={`meter-fill band-${band}`} />
      </svg>
      <span class="meter-num">{Math.round(score)}</span>
    </span>
  );
}

function flatten(obj: Record<string, unknown>, prefix = ''): [string, string][] {
  const out: [string, string][] = [];
  for (const [k, v] of Object.entries(obj)) {
    const label = (prefix ? `${prefix} › ` : '') + k.replace(/([A-Z])/g, ' $1').replace(/_/g, ' ').toLowerCase();
    if (v && typeof v === 'object' && !Array.isArray(v)) out.push(...flatten(v as Record<string, unknown>, label));
    else out.push([label, Array.isArray(v) ? v.join(', ') : v == null ? '—' : String(v)]);
  }
  return out;
}

/** A labelled meter with a "why" popover: explanation, inputs, rules and sources. */
export function Meter({ def, detail, score, sources, extra }: {
  def: MeterDef;
  detail?: MeterDetail | null;      // full detail from a person file
  score?: number | null;            // or just a score (lists, averages)
  sources: { label: string; href: string }[];
  extra?: ComponentChildren;        // extra "why" text (e.g. how an average was made)
}) {
  const s = detail ? detail.score : score ?? null;
  const band = s == null ? null : def.neutral ? null : bandOf(s);
  const label = `Why ${def.label.toLowerCase()} is ${s == null ? 'not scored' : `${Math.round(s)} out of 100`}`;
  return (
    <div class="meter">
      <Popover
        label={label}
        trigger={
          <>
            <span class="meter-label">{def.label}</span>
            <MeterBar score={s} neutral={def.neutral} />
            {band && <span class={`meter-band band-text-${band}`}>{BAND_TEXT[band]}</span>}
            <span class="why" aria-hidden="true">why?</span>
          </>
        }
      >
        <p class="pop-title">{def.label}{s != null && <> — <strong>{Math.round(s)}</strong>/100</>}</p>
        <p>{def.about}</p>
        {def.pending && s == null && !detail && <p class="note">{def.pending}</p>}
        {detail && <p><strong>Why:</strong> {detail.explanation}</p>}
        {extra}
        {detail && Object.keys(detail.inputs ?? {}).length > 0 && (
          <table class="inputs">
            <caption>Inputs used</caption>
            <tbody>
              {flatten(detail.inputs).map(([k, v]) => (
                <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>
              ))}
            </tbody>
          </table>
        )}
        <p class="pop-links">
          <a href={SCORING_URL} target="_blank" rel="noopener">Scoring rules ({def.yamlKey} in config/scoring.yaml)</a>
          {sources.map((x) => <> · <a href={x.href} target="_blank" rel="noopener">{x.label}</a></>)}
        </p>
        {def.neutral && <p class="muted small">Shown as a plain fact: a high or low number is neither good nor bad.</p>}
      </Popover>
    </div>
  );
}

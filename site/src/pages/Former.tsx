import { GUARDS } from '../config';
import { Ext, PartyTag, Photo } from '../components/bits';
import { Panel } from '../components/Panel';
import { PromisesPanel } from '../components/PromisesPanel';
import { dataUrl, ready, useFormer, useNewsSynopsis, usePromises } from '../data';
import { fmtDate, seat } from '../format';

/** Page for someone who has left Congress: what this site recorded about them stays readable. */
export function Former({ id }: { id: string }) {
  const former = useFormer(), promises = usePromises(id), news = useNewsSynopsis(id);
  if ([former, promises, news].some((l) => l.state === 'loading')) return <p class="muted">Loading…</p>;
  const row = ready(former)?.people.find((p) => p.id === id);
  const prom = ready(promises);
  const raw = ready(news);
  const min = GUARDS.news.min_articles_read;
  const syn = raw && raw.storiesRead >= min && raw.sources.length >= min ? raw : null;
  if (!row && !prom && !syn) return <p class="note">No one with id “{id}” is in the current roster. <a href="#/directory">Back to the directory</a>.</p>;
  const name = row?.name ?? prom?.name ?? id;
  const bioguide = /^[A-Z]\d{6}$/.test(id);

  return (
    <article class="member">
      <header class="m-head">
        {row && <Photo src={row.photo} alt={`Photo of ${name}`} size={110} />}
        <div class="m-id">
          <h1>{name}</h1>
          {row && <p class="m-role"><PartyTag party={row.party} /> Former {row.role}{row.state && ` · ${seat(row)}`}</p>}
          <p class="note">No longer in office{row && `: gone from the official roster by ${fmtDate(row.lastSeen)}`}. Their scores are no longer worked out. What this site recorded about them is kept below.</p>
          {bioguide && <p class="small"><Ext href={`https://www.congress.gov/member/${id}`}>Their full record on Congress.gov</Ext></p>}
        </div>
      </header>
      <div class="panels">
        <Panel title="Campaign promises" id="promises" summary={prom ? `last reviewed ${fmtDate(prom.lastReview)}` : 'never reviewed'} open>
          {() => prom
            ? <PromisesPanel id={id} meter={{ score: null, explanation: 'Scores are worked out for current members only.', inputs: {}, enoughData: false, band: null }} />
            : <p class="muted">Their promises were not reviewed before they left office.</p>}
        </Panel>
        {syn && (
          <Panel title="News" id="news" summary={`last summary, ${fmtDate(syn.date ?? syn.generated)}`}>
            {() => (
              <>
                <p>{syn.synopsis}</p>
                <p class="small">Sources: {syn.sources.map((x, i) => <>{i > 0 && ' · '}<a href={x.url} target="_blank" rel="noopener">{x.outlet ?? x.title}</a></>)}</p>
                <p class="muted small">Written by a scheduled Claude task on {fmtDate(syn.date ?? syn.generated)}; AI can make mistakes. <a href={dataUrl(`ai/news/${id}.json`)} target="_blank" rel="noopener">Source file</a>.</p>
              </>
            )}
          </Panel>
        )}
      </div>
    </article>
  );
}

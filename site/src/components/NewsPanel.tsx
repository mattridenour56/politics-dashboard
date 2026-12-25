import { useState } from 'preact/hooks';
import { GUARDS } from '../config';
import { dataUrl, ready, useHeld, useNews, useNewsSynopsis } from '../data';
import { ago, fmtDate } from '../format';
import type { NewsItem } from '../types';

const PAGE = 20;

/** News links + footage for one person (news/{id}.json), with the Phase 7 synopsis slot. */
export function NewsPanel({ id, rss }: { id: string; rss?: string | null }) {
  const news = useNews(id);
  const found = useNewsSynopsis(id);
  const raw = ready(found);
  // Same rule as pipeline/validate_ai.py: no summary without enough articles that were really read.
  const min = GUARDS.news.min_articles_read;
  const syn = raw && raw.storiesRead >= min && raw.sources.length >= min ? raw : null;
  const held = ready(useHeld(found.state === 'error'))?.held.some((h) => h.file === `ai/news/${id}.json`);
  const [onlyVideo, setOnlyVideo] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  if (news.state === 'loading') return <p class="muted">Loading news…</p>;
  if (news.state === 'error') return <p class="muted">No news file for this person yet ({news.message}).</p>;
  const n = news.data;
  const list = n.items.filter((i) => !onlyVideo || i.video);
  const videos = n.items.filter((i) => i.video).length;
  const f = n.footage;
  return (
    <>
      <div class="synopsis">
        <h3>Synopsis</h3>
        {syn ? (
          <>
            <p>{syn.synopsis}</p>
            {syn.sources?.length > 0 && (
              <p class="small">Sources: {syn.sources.map((x, i) => <>{i > 0 && ' · '}<a href={x.url} target="_blank" rel="noopener">{x.outlet ?? x.title}</a></>)}</p>
            )}
            {syn.footage?.length > 0 && (
              <p class="small">Footage: {syn.footage.map((x, i) => <>{i > 0 && ' · '}<a href={x.url} target="_blank" rel="noopener">▶ {x.title}</a></>)}</p>
            )}
            <p class="muted small">Written by a scheduled Claude task on {fmtDate(syn.date ?? syn.generated)} from {syn.storiesRead} articles it read
              {syn.window ? ` published ${fmtDate(syn.window.from)} – ${fmtDate(syn.window.to)}` : ''}. Neutral summary; its facts come from the linked articles, but AI can make mistakes.{' '}
              <a href={dataUrl(`ai/news/${id}.json`)} target="_blank" rel="noopener">Source file</a>.</p>
          </>
        ) : held || raw ? (
          <p class="muted small">The latest summary was held back because it did not pass its checks. See <a href="#/status">status</a>.</p>
        ) : <p class="muted small">No summary yet. A scheduled Claude task writes a few each day, starting with the President, cabinet and congressional leaders.</p>}
      </div>

      <div class="toolbar">
        <span>{n.items.length} stories in the last {n.windowDays} days{videos ? `, ${videos} with video` : ''}</span>
        {videos > 0 && <label class="check"><input type="checkbox" checked={onlyVideo} onChange={() => setOnlyVideo(!onlyVideo)} /> Video only</label>}
      </div>
      {n.items.length === 0 ? (
        <p class="muted">{n.lastSearched ? 'No stories found in the window.' : 'Not searched yet — each person is searched every few nights.'}</p>
      ) : (
        <ul class="news-list">
          {list.slice(0, limit).map((i) => <Story key={i.url} i={i} />)}
        </ul>
      )}
      {list.length > limit && <button type="button" class="btn" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, list.length - limit)} more</button>}

      <h3>Footage</h3>
      <ul class="chips">
        {f.cspanPerson && <li><a href={f.cspanPerson} target="_blank" rel="noopener">▶ C-SPAN person page</a></li>}
        <li><a href={f.cspanSearch} target="_blank" rel="noopener">▶ C-SPAN video search</a></li>
        {f.floorVideo && <li><a href={f.floorVideo.url} target="_blank" rel="noopener">▶ {f.floorVideo.label}</a></li>}
        {f.floorDays?.map((d) => <li key={d.date}><a href={d.url} target="_blank" rel="noopener">▶ Floor, {fmtDate(d.date)}</a></li>)}
        {rss && <li><a href={rss} target="_blank" rel="noopener">Their own press feed</a></li>}
      </ul>
      {f.note && <p class="muted small">{f.note}</p>}

      <p class="muted small">
        Found by searching <a href={n.sources.gdelt} target="_blank" rel="noopener">GDELT</a> and{' '}
        <a href={n.sources.googleNews} target="_blank" rel="noopener">Google News</a> for <span class="mono">{n.query.google}</span>
        {n.lastStatus?.gdelt && n.lastStatus.gdelt !== 'ok' && <> (GDELT could not be reached on the last search, so these came from Google News)</>}.
        {' '}Last searched {ago(n.lastSearched?.gdelt ?? n.lastSearched?.google)}; searched {n.nextSearch}.
        {' '}Links go to the outlets; some may be paywalled. <a href={dataUrl(`news/${id}.json`)} target="_blank" rel="noopener">Data file</a>.
      </p>
    </>
  );
}

function Story({ i }: { i: NewsItem }) {
  return (
    <li class="story">
      <a href={i.url} target="_blank" rel="noopener">
        {i.video && <span class="video-tag" title="Video">▶ video</span>}{i.title}
      </a>
      <div class="muted small">{i.outlet ?? i.domain} · {fmtDate(i.date)}</div>
    </li>
  );
}

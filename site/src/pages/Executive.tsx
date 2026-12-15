import { useEffect, useState } from 'preact/hooks';
import { useCore } from '../context';
import { dataUrl, loadJson } from '../data';
import { memberHref } from '../router';
import { Ext, PartyTag, Photo } from '../components/bits';
import type { Person } from '../types';

export function Executive() {
  const { index, groups } = useCore();
  const people = index.people.filter((p) => p.chamber === 'executive');
  const [detail, setDetail] = useState<Record<string, Person>>({});
  useEffect(() => {
    // Executive files are small (a few KB each), so load them all for the cards.
    people.forEach((p) => loadJson<Person>(`people/${p.id}.json`).then((d) => setDetail((x) => ({ ...x, [p.id]: d })), () => undefined));
  }, [index]);
  return (
    <>
      <h1>President and cabinet</h1>
      <p class="muted">Policy actions (executive orders, rules) and news arrive in Phase 6. Source: <Ext href={groups?.sources?.executive ?? 'https://www.whitehouse.gov/administration/the-cabinet/'}>whitehouse.gov</Ext>, kept in <a href="https://github.com/mattridenour56/politics-dashboard/blob/main/config/executive.yaml" target="_blank" rel="noopener">config/executive.yaml</a>.</p>
      <div class="cards">
        {people.map((p, i) => {
          const d = detail[p.id];
          return (
            <a class={`exec-card ${i < 2 ? 'exec-top' : ''}`} key={p.id} href={memberHref(p.id)}>
              <Photo src={p.photo} alt="" size={i < 2 ? 64 : 44} />
              <div>
                <div class="exec-role muted small">{p.role}</div>
                <div class="exec-name">{p.party && <PartyTag party={p.party} />} {p.name}</div>
                {d?.department && <div class="small">{d.department}</div>}
                {d?.verify && <div class="muted small" title={d.verifyNote ?? ''}>details being checked</div>}
                <div class="muted small">Actions & news: Phase 6</div>
              </div>
            </a>
          );
        })}
      </div>
      <p class="muted small">Data: <a href={dataUrl('index.json')} target="_blank" rel="noopener">index.json</a> and each card's file.</p>
    </>
  );
}

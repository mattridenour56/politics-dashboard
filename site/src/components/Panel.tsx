import type { ComponentChildren } from 'preact';
import { useState } from 'preact/hooks';

/** Expandable panel. Children render only once opened, so heavy data loads on demand. */
export function Panel({ title, summary, children, open: start = false, id }: {
  title: string; summary?: ComponentChildren; children: () => ComponentChildren; open?: boolean; id?: string;
}) {
  const [open, setOpen] = useState(start);
  return (
    <details class="panel" open={start} id={id} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary><span class="panel-title">{title}</span>{summary && <span class="panel-sum muted">{summary}</span>}</summary>
      <div class="panel-body">{open && children()}</div>
    </details>
  );
}

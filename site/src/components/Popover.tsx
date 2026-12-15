import type { ComponentChildren } from 'preact';
import { useEffect, useRef, useState } from 'preact/hooks';

/** A button that opens a small panel. Closes on Escape, outside click, or the button. */
export function Popover({ label, trigger, children, class: cls = '', align = 'left' }: {
  label: string; trigger: ComponentChildren; children: ComponentChildren; class?: string; align?: 'left' | 'right';
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); btn.current?.focus(); } };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);
  return (
    <span class={`pop ${cls}`} ref={box}>
      <button ref={btn} type="button" class="pop-trigger" aria-expanded={open} aria-label={label} onClick={() => setOpen(!open)}>
        {trigger}
      </button>
      {open && <div class={`pop-panel pop-${align}`} role="dialog" aria-label={label}>{children}</div>}
    </span>
  );
}

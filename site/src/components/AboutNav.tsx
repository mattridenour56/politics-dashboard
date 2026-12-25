const PAGES = [['methods', 'How it works'], ['fairness', 'Fairness report'], ['status', 'Status']] as const;

/** Links between the three pages that explain the site itself. */
export function AboutNav({ page }: { page: string }) {
  return (
    <nav class="about-nav" aria-label="About this site">
      {PAGES.map(([id, label]) => <a key={id} href={`#/${id}`} aria-current={page === id ? 'page' : undefined}>{label}</a>)}
    </nav>
  );
}

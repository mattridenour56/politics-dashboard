import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';
import { parse } from 'yaml';

// Every threshold the site uses comes from config/scoring.yaml (CLAUDE.md rule 3).
// It is read once at build time and baked into the site as __SCORING__.
const read = (name: string) => parse(readFileSync(new URL(`../config/${name}`, import.meta.url), 'utf8'));
const scoring = read('scoring.yaml');
// Data-quality rules for the Status page (what counts as late, plain names).
const guards = read('guards.yaml');
// Promise limits, for the "How it works" page.
const promiseLimits = read('pipeline.yaml').ai.promises;
const pick = (o: Record<string, unknown>, keys: string[]) => Object.fromEntries(keys.filter((k) => k in o).map((k) => [k, o[k]]));
const each = (o: Record<string, Record<string, unknown>>, keys: string[]) =>
  Object.fromEntries(Object.entries(o).map(([k, v]) => [k, pick(v, keys)]));

// base './' makes every asset path relative, so the site works at
// https://<user>.github.io/politics-dashboard/ and when previewed locally.
export default defineConfig({
  base: './',
  plugins: [preact()],
  define: {
    __SCORING__: JSON.stringify({
      bands: scoring.bands,
      dashboard: scoring.dashboard,
      promises: {
        labels: scoring.promise_adherence.status_labels,
        definitions: scoring.promise_adherence.status_definitions,
        maxPerPerson: promiseLimits.max_promises_per_person,
        maxPerCampaign: promiseLimits.max_promises_per_campaign,
      },
      // Shown on the "How it works" page, so the text can never disagree with the rules.
      rules: pick(scoring, ['attendance', 'party_line', 'effectiveness', 'bipartisanship', 'donor_sources', 'promise_adherence', 'allies']),
    }),
    __GUARDS__: JSON.stringify({
      news: guards.news,
      sources: each(guards.sources, ['label', 'what', 'schedule', 'max_age_hours', 'min_items']),
      tasks: each(guards.tasks, ['label', 'what', 'schedule', 'max_age_hours', 'first_due']),
    }),
  },
  build: { outDir: 'dist', emptyOutDir: true },
});

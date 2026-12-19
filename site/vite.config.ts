import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';
import { parse } from 'yaml';

// Every threshold the site uses comes from config/scoring.yaml (CLAUDE.md rule 3).
// It is read once at build time and baked into the site as __SCORING__.
const scoring = parse(readFileSync(new URL('../config/scoring.yaml', import.meta.url), 'utf8'));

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
      },
    }),
  },
  build: { outDir: 'dist', emptyOutDir: true },
});

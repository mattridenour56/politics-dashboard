import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';

// base './' makes every asset path relative, so the site works at
// https://<user>.github.io/politics-dashboard/ and when previewed locally.
export default defineConfig({
  base: './',
  plugins: [preact()],
  build: { outDir: 'dist', emptyOutDir: true },
});

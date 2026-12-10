# Working rules for Claude on this repo

1. **Read `docs/PLAN.md` first**, then `docs/DATA.md`. They describe the goal,
   the phases and every data file. Tick the phase off in PLAN.md's Status list
   when you finish it.
2. **The owner is not a developer.** Explain anything they must click or do in
   plain, numbered steps (which page, which button). Make technical choices
   yourself and say what you chose.
3. **Scoring lives in `config/scoring.yaml`.** Never hard-code a weight,
   threshold or cap in Python or TypeScript. Every knob gets a comment saying
   what it does. Major-bill thresholds live in `config/major_bills.yaml`.
4. **Never commit secrets.** API keys come only from the environment variables
   `CONGRESS_API_KEY` and `FEC_API_KEY`. Never print them, log them, or put them
   in URLs that get written to disk or JSON (strip `api_key` from any stored URL).
5. **Keep `docs/DATA.md` up to date** with the shape of every JSON file under
   `site/public/data/` whenever you add or change one.
6. **Free only.** No paid services, no paid Anthropic API calls from code. Judgment
   work is done by Claude scheduled tasks writing to `site/public/data/ai/`.
7. **One fetcher, one output.** Each fetcher in `pipeline/fetchers/` writes its
   own files and records its status in `meta.json` through the runner, so one
   failing source never breaks the others. Use polite rate limiting, retries,
   and cache raw downloads in `.cache/`.
8. **Never fake data.** Missing data is `null` with a note, not zero. Sample data
   must be clearly labeled as sample.
9. **Every number on screen links to its source.**
10. **Front end:** Vite + Preact + TypeScript, plain CSS, hash routing. Build with
    `cd site && npm ci && npm run build`. Keep `index.json` under ~300 KB.
11. **Pipeline:** Python 3.12. Run everything with `python pipeline/run_all.py`
    from the repo root; run one source with `python pipeline/run_all.py --only NAME`.
12. Work on the branch you were given and open a pull request at the end of each
    phase, with a "Done when" checklist the owner can follow.

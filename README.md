# politics-dashboard

A free, self-updating dashboard tracking every current U.S. House member, Senator, the President and the cabinet.

Live site: https://mattridenour56.github.io/politics-dashboard/

## How it works

- `docs/PLAN.md` — the project plan and phase list (start here).
- `docs/DATA.md` — the shape of every data file.
- `docs/GO_PUBLIC.md` — what to settle before sharing the site widely.
- `config/guards.yaml` — data-quality rules (what counts as stale, missing or suddenly shrunken data).
- `config/scoring.yaml` — every meter's rules and weights, with comments. Edit and rerun the nightly workflow to change scores.
- `site/` — the website (Vite + Preact). `pipeline/` — the nightly data scripts (Python).
- `.github/workflows/` — `deploy` publishes the site; `nightly` refreshes data at 3:17 AM Eastern.
- On the site: [How it works](https://mattridenour56.github.io/politics-dashboard/#/methods), [Fairness report](https://mattridenour56.github.io/politics-dashboard/#/fairness), [Status](https://mattridenour56.github.io/politics-dashboard/#/status).

Independent project. Not affiliated with or endorsed by the U.S. government, any campaign or any party.

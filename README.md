# politics-dashboard

A free, self-updating dashboard tracking every current U.S. House member, Senator, the President and the cabinet.

Live site: https://mattridenour56.github.io/politics-dashboard/

## How it works

- `docs/PLAN.md` — the project plan and phase list (start here).
- `docs/DATA.md` — the shape of every data file.
- `config/scoring.yaml` — every meter's rules and weights, with comments. Edit and rerun the nightly workflow to change scores.
- `site/` — the website (Vite + Preact). `pipeline/` — the nightly data scripts (Python).
- `.github/workflows/` — `deploy` publishes the site; `nightly` refreshes data at 3:17 AM Eastern.

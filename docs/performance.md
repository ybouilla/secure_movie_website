# Performance and energy

## Front end

## Bundle size

`scripts/bundle_report.py` shows which packages the JavaScript bundles are made of (it reads the source maps of the build, no dependency to install):

```shell
cd frontend && npm run build && cd ..
python scripts/bundle_report.py --top 15
```

It found that **one package, `react-world-flags`, was 64 % of the main bundle**: it inlines the flags of all 256 countries (3.7 MB) to show at most 27 in the language dropdown. The charting libraries (echarts, recharts) were the second cost. What changed:

| | before | after |
|---|---|---|
| `main.js`, minified | 5,911 KB | **654 KB** |
| `main.js`, gzipped (what nginx sends) | 1,891 KB | **201 KB** |
| the home page downloads | 1 file of 5.9 MB, charts and 256 flags included | 654 KB of JavaScript and 1 KB of CSS; no chart code, no flag |

- **Flags** are 27 small SVG files in `frontend/public/flags/` (one per country of `languages.json`, 94 KB together), displayed by `src/Flag.js`. The browser downloads one only when it is shown, i.e. when the dropdown is opened. Adding a language: copy its country's SVG there (a test checks it).
- **The statistics page** is a separate chunk (`React.lazy` in `src/AppRoutes.js`, 476 KB gzipped, with echarts and recharts), downloaded when the page is opened. It starts downloading as soon as the pointer or the keyboard reaches the "Movies Statistics" link, so the click itself does not wait.
- The statistics chunk still contains two charting libraries (echarts for the box plots, recharts for the rest). Keeping only one would shrink it further.

## Keeping it small: budget and Lighthouse

Two automatic checks run in CI so that the numbers above do not creep back up. Both fail the job when a limit is crossed, and both print a readable report.

**Size budget (Playwright).** `frontend/e2e_tests/budget.spec.js` loads the real site and measures what a first visit downloads, gzipped as nginx sends it (the posters, which come from TMDB, are not counted). The limits are in `frontend/performance-budget.json`:

| | measured | limit |
|---|---|---|
| home page: JavaScript | 230 KB | 260 KB |
| home page: requests to the site / API requests / flag files | 4 / 1 / 0 | 6 / 1 / 0 |
| statistics page: extra JavaScript (the charts) | 550 KB | 620 KB |
| statistics page: API requests | 2 | 2 |

It runs with the other end-to-end tests (`cd frontend && npx playwright test`, after `npm run build`). The table appears in the job summary of the run. Raise a limit only on purpose, in the same pull request as the change that needs it.

**Lighthouse CI.** The `lighthouse-test` job starts the whole stack (nginx compresses and sets cache headers, as in production) and runs [Lighthouse](https://developer.chrome.com/docs/lighthouse) 3 times on the home page (`frontend/lighthouserc.json`). The report (scores, timings, what is downloaded, failing accessibility checks, biggest savings) is added to the job summary, uploaded as the `lighthouse-reports` artifact (with the full HTML reports) and, on pull requests, posted as a comment that is updated at each push. Only the amount of JavaScript downloaded is a hard limit (270 KB); the scores and timings are warnings, because they vary from run to run. To read a run you did yourself: `python scripts/lighthouse_summary.py`. (Running `lhci` on WSL leaves its temporary Chrome profiles, about 12 MB each, in folders named like `C:\Users\...\lighthouse.XXXXXX` in the current directory: git ignores them, delete them after a local run. CI is not affected.)

The first report already shows work to do: accessibility scores 86 (the language select and the two handles of the year slider have no accessible name, the active navigation link has too little contrast, and the movie titles are `h6` headings right after the page's `h1`), and about 240 KB of JavaScript that the home page downloads but does not use.

## Latency in CI

The `latency-test` job warms up the stack, then runs 50 simulated users for 1 minute with the nginx cache bypassed and 1 minute with it on. The load generator and the stack share one CI machine: the figures are useful to compare runs, not as the latency of a real deployment. The cache badge of the README reads "without → with" the nginx cache.

## Energy consumption in CI

The `energy-test` job estimates what the stack costs in energy, using [Eco CI](https://github.com/green-coding-solutions/eco-ci-energy-estimation) (it models the energy of the CI machine from its CPU use; nothing is sent outside GitHub). It measures three phases: 30 s idle, then 40 s of the same Locust load with the nginx cache bypassed, then with the caches on. The job summary shows Eco CI's table and `scripts/energy_report.py` adds the energy per request, with and without the idle share (it reads `/tmp/eco-ci/lap-data.json`, written because the job sets `json-output: true`). The expected result: the caches lower the energy per request.

These are **estimates** from a model of a shared virtual machine, not a power meter, and Locust runs on that same machine, so its own energy is included: use them to compare runs and catch a regression, not as an absolute figure. The job stays non-blocking until it has passed on GitHub. The script can be tried locally on a file of the same format:

```bash
echo '{"steps":[{"label":"idle","energy_joules":"60","time":"30"},{"label":"load","energy_joules":"400","time":"40"}]}' > lap.json
python scripts/energy_report.py --data lap.json --idle idle --phase "load=1000"
```

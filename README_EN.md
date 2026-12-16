# ScoutLab

A football analysis engine that turns **free StatsBomb open data** into an Arabic
scouting report on a named opponent, plus a match page that plays a recorded
match back as if it were live. The report is written in Egyptian Arabic with the
technical terms kept in English, and every claim in it is tied to a number that
is printed next to it.

This is a study and portfolio project, not a product for sale. The data belongs
to StatsBomb; see [Data and licence](#data-and-licence).

- Arabic documentation: [README.md](README.md)
- How every number is computed, for a student: [docs/EXPLAINED_AR.md](docs/EXPLAINED_AR.md)
- Design decisions with their sources and measured contrast ratios: [docs/DESIGN_AR.md](docs/DESIGN_AR.md)

## What it produces

| Output | Command | What is in it |
|---|---|---|
| Scouting report (HTML + PDF) | `python -m scoutlab report` | Team profile for the next opponent: measured metrics against the competition average, recorded formation and its changes, weaknesses ordered by how much xG they concede, a counter-plan marked as a hypothesis, and an appendix that lists the source and the limits of every number |
| Per-player verdicts (HTML + PDF) | `python -m scoutlab verdicts` | For one match with 360 freeze frames: each player gets a verdict that separates *chose right and failed to execute* from *chose wrong*, with the model limits printed under the table |
| Match page | `python -m scoutlab serve` → `/replay` | The recorded match with the real video, live counters, tracking boxes when a video source is connected, and a comparison against the hand-recorded events |
| Web report | `/report` | The same report rendered in the browser |

The engine is separate from the web layer: `metrics.py`, `analysis.py`,
`findings.py`, `report.py` and `replay.py` do not import Flask. The video module
feeds the same engine through `stream.analyse_stream(events, team, opp,
min_confidence)`, so a vision pipeline can replace the recorded events without
touching the analysis.

## Honest status

What is measured, and what is not:

- **Measured from recorded events.** Passes, progressive passes, build-out,
  final-third and box entries by channel, losses and the shots that follow them,
  pressures, PPDA, set pieces, shots and xG by situation, per-player counts.
  These come from StatsBomb's hand-recorded events.
- **Inferred, and labelled as such in the report.** The press trigger (the
  opponent event that preceded a pressure, 6-second cap), the marking scheme at
  set pieces, the recommended formation, and the counter-plan. Each one is
  written as a hypothesis with its evidence.
- **Decision quality (VAEP) only where 360 freeze frames exist.** The per-player
  verdicts use a completion model trained on 20 matches (12 from World Cup 2022,
  8 from Euro 2020, 18,373 passes) and evaluated on a held-out match: AUC 0.8362,
  Brier 0.1219. The Africa Cup of Nations 2023 has no freeze frames, so the AFCON
  report carries no decision section at all rather than an inferred one.
- **The video module is not finished.** On a 40-second window it finds 4 passes
  against 17 recorded by hand (recall about 24%), pitch positions are off by 30
  to 35 units away from the calibration points, and players have no names yet.
  Those numbers are shown on the match page itself, not hidden. Video output is
  never presented as equivalent to the recorded events.
- **Replay, not live.** The match page plays a recorded match. A true live feed
  needs a paid source.

## Install and run

Python 3.11 or newer.

```bash
pip install -r requirements.txt

python -m scoutlab list                    # competitions available in the open data
python -m scoutlab serve                   # web app on http://127.0.0.1:8000
python -m scoutlab report --competition 1267 --season 107 \
    --team "Congo DR" --before 2024-01-28 --for-team Egypt --out out/
python -m scoutlab verdicts --match-id 3869685 --home Argentina --away France --out out/
python -m scoutlab validate --competition 1267 --season 107
python -m scoutlab warm --competition 1267 --season 107 --analysis
```

Notes:

- `--before YYYY-MM-DD` keeps only matches played before that date, which is what
  makes a report a pre-match report instead of a post-tournament review. Drop it
  (or move it past the final) to profile the whole tournament.
- PDF export needs Chrome or Chromium installed, because it prints the HTML
  through headless Chrome. The HTML report works without it.
- `python -m scoutlab warm` downloads a competition once and caches the analysis
  per match, so later reports run offline. `precomputed/` already holds the
  Africa Cup of Nations 2023 analysis, so the first AFCON report opens without a
  network connection. Verified with an empty cache inside a network namespace: the
  report generated in about 4 seconds with no network at all.
- The cache directory is `data_cache/` by default; set `SCOUTLAB_CACHE` to move it.

## Repository layout

| Path | Role |
|---|---|
| `scoutlab/data.py` | Downloads and caches StatsBomb open data. No keys, no scraping. |
| `scoutlab/metrics.py` | Per-match counters and the derived metric layer (`derive`). |
| `scoutlab/analysis.py`, `findings.py` | Competition benchmark, ranking, and the sentences that carry the numbers. |
| `scoutlab/weakness.py`, `plan.py`, `winners.py` | Weaknesses ordered by conceded xG, the counter-plan hypothesis, and what separates winners from losers inside a competition. |
| `scoutlab/report.py`, `charts.py`, `theme.py` | Arabic RTL HTML and PDF, charts, and the print stylesheet with the fonts embedded. |
| `scoutlab/replay.py`, `stream.py`, `ratings.py`, `video_source.py` | Match state at any second, the event-stream seam, player ratings, and the video source contract. |
| `scoutlab/decision.py`, `vaep.py`, `xt.py`, `verdicts.py` | Decision versus execution: xT grid, completion model, four-way verdict per player. |
| `scoutlab/web/` | Flask app: landing page, report form, match page. Thin by design. |
| `tests/` | Offline unit tests for the engine. |
| `docs/` | Arabic explanations, the video contract, and the design record. |

## Tests

```bash
python -m unittest discover -s tests -t .
```

67 tests, all offline: they build small synthetic event lists whose answers are
known by hand and assert the engine's rules (progressive pass thresholds, box and
channel entries, the 15-second dangerous-shot window, the 5-second press regain
window, Wilson inputs, per-90 scaling in live mode, replay clock clamping, feed
filtering, and the confidence filter in `analyse_stream`). No test touches the
network or needs a cache file: the suite also passes inside a network namespace.

CI runs the same command on every push and pull request for Python 3.11 and 3.12
in `.github/workflows/tests.yml`.

## Deploy

`render.yaml` is a Render blueprint for the free tier: one worker, `/health` as
the health check, the cache on ephemeral disk. The free plan sleeps after about
15 idle minutes and takes roughly a minute to wake, and the box is small (512 MB,
under one CPU), so the first report for a competition that is not cached yet can
take 30 seconds to two minutes.

One-command deploy from a fork or a copy of this repository:

```bash
./deploy.sh https://github.com/<you>/scoutlab
```

or open `https://render.com/deploy?repo=https://github.com/<you>/scoutlab`.
`DEPLOY.md` has the Arabic walkthrough.

## Data and licence

- Code: MIT, see [LICENSE](LICENSE).
- Data: StatsBomb open data, used under the StatsBomb Public Data User Agreement.
  It may not be redistributed or modified, and published analysis must credit
  StatsBomb and carry its logo. This repository downloads the data at run time
  and does not ship it; `data_cache/` is not committed. Commercial use of the
  data or of analysis derived from it needs a StatsBomb commercial licence.
  [ATTRIBUTION.md](ATTRIBUTION.md) has the detail, including where to put
  `assets/statsbomb-logo.png`.

## Licences

The code is MIT. The vision model weights in `models/vision/` are YOLOv8 under AGPL-3.0 and are not covered by that MIT grant; see [LICENSES.md](LICENSES.md).

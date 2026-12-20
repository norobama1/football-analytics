# Football Scouting Analytics Platform

A scouting analytics pipeline built around one core idea: don't just consume
someone else's xG number, build the model, then use it as the foundation for
two scouting products — an undervalued-player finder and a similar-player
recommendation engine.

This README documents scope, data, and methodology as of the end of Week 1
(setup and data-source confirmation). No model or pipeline code exists yet;
that starts in Week 2.

## Why a custom xG model

Every football analytics portfolio project cites someone else's xG. Building
the model from shot-level data (location, body part, situation, previous
action) and validating it against an established model's numbers is the
credibility layer everything else sits on: it shows the underlying modeling
skill instead of just consuming a vendor's output, and it means the
undervalued-player score and the similarity vectors are built from a metric
this project understands end to end.

## Architecture

```
Understat shot snapshot, FBref, Transfermarkt, StatsBomb open data (raw sources)
        |
        v
cleaned player-season master dataset (entity-resolved across sources)
        |
        v
custom xG model (trained on Understat shots, validated season-by-season,
                 benchmarked against Understat's and StatsBomb's own xG)
        |
        v
player profiles (per-90 stats + custom xG, merged, league-strength weighted)
        |
        +--> similar-player engine (position-specific vectors, KNN/cosine)
        |
        +--> undervalued-player finder (performance vs. market value, backtested)
        |
        v
FastAPI backend (REST endpoints for all three)
        |
        v
Power BI dashboard (Player Explorer / Similar Players / Undervalued Radar)
        |
        v
Docker + hosted deployment (Render / Railway / Fly.io)
```

## v1 scope

- **Leagues:** Premier League, Bundesliga
- **Player profiles, similarity, undervalued finder:** 2023-2024 and 2024-2025
- **xG model:** trained on a longer shot history so it can be evaluated with a
  season-based split (see below)
- Extending coverage later is a config change (`config/leagues.yaml`,
  `config/seasons.yaml`), not a code change.

| xG split | Seasons | Shots (both leagues) |
|---|---|---|
| Training | 2018-2019 to 2022-2023 | ~87,500 |
| Validation | 2023-2024 | ~19,000 |
| Test | 2024-2025 (partial, see below) | ~8,800 |

## Data sources

| Source | What it provides | How it's obtained | Role |
|---|---|---|---|
| **Understat** (shot snapshot) | Shot-level rows: coordinates, outcome, situation, body part, previous action, player, match, and Understat's own xG. 185,418 shots across both leagues, 2014-15 to 2024-25 | Archived copy from the [worldfootballR_data](https://github.com/JaseZiv/worldfootballR_data) repository (`data/understat_shots`), converted from `.rds` to CSV with `scripts/convert_rds.py` | Training and evaluation data for the custom xG model. Understat's xG column is a benchmark only, never a model input |
| **StatsBomb open data** | Event data with richer shot features. For these leagues: Premier League and Bundesliga 2015-16, plus Bayer Leverkusen's 2023-24 Bundesliga season | [`statsbombpy`](https://github.com/statsbomb/statsbombpy) against the public open-data competitions | Secondary xG model with richer features, benchmarked against StatsBomb's own xG; Leverkusen 2023-24 as a modern holdout |
| **FBref** | Per-90 player stats for player profiles | Scraped (`requests` + `BeautifulSoup`, or `soccerdata`) | Player profiles. Advanced stats (xG, progressive passing) were reported removed in January 2026 after Opta ended its arrangement; availability is confirmed before Week 2 work starts |
| **Transfermarkt** | Market values, transfer history, age, contracts | Scraped (`requests` + `BeautifulSoup`) | The market-value side of the undervalued score and the outcomes for the backtest. Values are Transfermarkt's crowd-sourced estimates, not transaction prices |

Shot data comes from [Understat](https://understat.com). Raw and converted
data files live under `data/` and are not committed to the repository.

### Data status and limitations

- **Understat is frozen.** understat.com currently serves only a
  maintenance page, so live scraping is not an option. The shot data is a
  snapshot from the worldfootballR_data repository, which was archived on
  18 September 2025 and is no longer updated. The project documents this
  rather than hiding it.
- **2024-2025 is partial.** The Premier League snapshot ends on 4 January
  2025 (5,211 shots) and the Bundesliga on 22 December 2024 (3,605 shots).
  The test split and the 2024-2025 profile metrics reflect part of a season;
  rates are per-90 and minimum-minutes thresholds apply.
- **StatsBomb's league data is old.** The full-league open data for these
  leagues is 2015-16, which is why the main model trains on Understat shots
  and StatsBomb serves as a secondary model and a modern holdout.
- **Different features.** Understat has fewer shot features than StatsBomb
  (no freeze-frame or assist-type detail), so the main model is simpler by
  design.

### Known data quirks

These are handled in the cleaning step and covered by tests:

- Own goals appear as shot rows (`result == "OwnGoal"`) and are removed:
  they are not attempts at goal by the shooter.
- The home/away flag is split across two columns (`h_a` and `home_away`):
  older rows fill one, newer rows the other. They are merged into one.
- `lastAction` has a real category named `"None"` (no previous action).
  `pandas.read_csv` turns it into a missing value by default, so the file is
  read with `keep_default_na=False`.
- Identifier and season columns arrive as floats (`2014.0`) from the R
  format and are cast to integers.
- The `.rds` files use different text encodings, so conversion tries one
  reader and falls back to another.

## Methodology plan

**Custom xG model (Weeks 4-5).** Binary classification of whether a shot is a
goal, trained on Understat shots for 2018-19 to 2022-23. Features: shot
distance and angle derived from the pitch coordinates, situation (open play,
corner, set piece, free kick), body part, previous action (rare categories
grouped), and minute. Penalties are modeled separately with a conversion rate
estimated from the training data, since they behave nothing like open-play
shots. The final score and Understat's xG are never features: the first
leaks the outcome and the second is the benchmark. Evaluation is by season,
never random: validate on 2023-24, test on 2024-25, scored with Brier score,
log loss and calibration plots. The model's output is compared with
Understat's xG on the same shots. A second model trained on StatsBomb's
richer event features is compared with StatsBomb's own xG, with Leverkusen's
2023-24 season as a modern holdout. The goal isn't to beat the benchmarks;
it's to show the model reasons about the same shots the same way.

**Undervalued-player finder (Weeks 8-9).** Combines a performance
percentile (per-90 output plus the custom xG, weighted by league strength)
against a market-value percentile, using the weights in `config/weights.yaml`.
It flags players who rank high on performance but low on market value
relative to positional peers, then is backtested against what actually
happened next (a transfer to a bigger league, a first senior call-up). The
shot history going back to 2014-15 makes backtest windows with known outcomes
possible; the exact design is fixed in Weeks 8-9, and its false positives are
documented as carefully as its hits.

**Similar-player engine (Week 7).** Position-specific feature vectors (a
striker's vector isn't a center-back's) combined via the group weights in
`config/weights.yaml`, compared with KNN/cosine similarity. Supports filters
for age, budget, and league so results are scouting-relevant, not just
statistically similar.

Entity resolution across sources (matching the same player by name, birth
date, and club/season) is the main technical risk in Weeks 2-3 and is called
out explicitly rather than assumed to be trivial.

## Config system

Nothing about leagues, seasons, or feature weights is hardcoded. Three YAML
files, loaded and validated through `src/scouting/config.py`:

- `config/leagues.yaml` — which leagues are in scope, plus the per-source
  identifiers each loader needs (FBref competition ID, Understat league name
  and shot-file name, Transfermarkt competition code)
- `config/seasons.yaml` — the xG training, validation and test seasons, and
  the profile seasons, in canonical `YYYY-YYYY` form
- `config/weights.yaml` — the feature weights behind the undervalued score
  and the similarity vector, so changing them later (once the Week 8-9
  backtest justifies it) doesn't touch model code

`load_config()` validates on load: league codes must be unique, seasons must
be `YYYY-YYYY` with consecutive years, the xG seasons must run chronologically
(training, then validation, then test) with no overlap, and each weight group
must sum to 1.0. A malformed config fails immediately with a specific error
instead of silently producing wrong results three pipeline stages later.

## Repo structure

```
football-scouting-analytics/
├── config/
│   ├── leagues.yaml
│   ├── seasons.yaml
│   └── weights.yaml
├── scripts/
│   └── convert_rds.py      # one-time .rds -> CSV conversion for the shot files
├── src/scouting/
│   ├── __init__.py
│   └── config.py
├── tests/
│   └── test_config.py
├── data/
│   ├── raw/                # source files and converted CSVs, gitignored
│   │   └── understat/
│   ├── interim/            # entity-resolved, pre-merge, gitignored
│   └── processed/          # final player-season master dataset, gitignored
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate          # .venv\Scripts\activate on Windows
pip install -r requirements.txt
pip install -e .                   # installs the scouting package for imports
python -m pytest                   # confirms the config system loads and validates
```

Shot data (not committed): download `epl_shot_data.rds` and
`bundesliga_shot_data.rds` from `data/understat_shots` in the
worldfootballR_data repository into `data/raw/understat/`, then convert them:

```bash
python scripts/convert_rds.py data/raw/understat/epl_shot_data.rds
python scripts/convert_rds.py data/raw/understat/bundesliga_shot_data.rds
```

## Roadmap

| Week | Focus | Status |
|---|---|---|
| 1 | Setup, scoping, data-source confirmation | Done |
| 2-3 | Data foundation: loaders, cleaning, entity resolution, unified dataset | Not started |
| 4-5 | Custom xG model: build + validate | Not started |
| 6 | Merge xG into player profiles, league-strength weighting | Not started |
| 7 | Similar-player engine | Not started |
| 8-9 | Undervalued-player finder + backtesting | Not started |
| 10 | FastAPI backend | Not started |
| 11 | Power BI dashboard | Not started |
| 12 | Deployment & packaging | Not started |
| 13 | Resume/interview prep | Not started |

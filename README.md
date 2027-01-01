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
- **Player profiles, similarity, undervalued finder:** 2020-2021 and
  2021-2022, all outfield positions plus goalkeepers (with their own feature
  group). These are the last complete seasons of the FBref snapshot, and they
  leave four years of Transfermarkt history to check the undervalued finder
  against (see data status below)
- **Current players layer:** 2024-2025, one full season for all positions, used
  for searching and the demo. It is not part of the backtest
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
| **FBref** (archived snapshot) | Player-season stats for the Premier League and Bundesliga: standard, shooting, passing, defense, possession, misc, playing time, goalkeeping and advanced goalkeeping (PSxG). Tackles, interceptions, pressures, progressive passes and carries, touches and xA are all present for 2018-19 to 2021-22 | Archived copy of the `fb_big5_advanced_season_stats` release in the [worldfootballR_data](https://github.com/JaseZiv/worldfootballR_data) repository (`big5_player_<stat>.rds`), converted to CSV with `scripts/convert_rds.py` | Per-90 features for player profiles. FBref itself removed its advanced stats in January 2026 after Opta ended its arrangement, so a live scrape is not an option |
| **FBref** (2024-25 export) | A full season of player stats for the Big 5 leagues (267 columns, one row per player and club): defensive actions, progressive passing and carrying, touches, shot and goal creation, xG/xAG, playing time and goalkeeping including PSxG. 574 Premier League and 492 Bundesliga rows; the maximum of 3,420 minutes is a full 38-match season | The Kaggle dataset [`hubertsidorowicz/football-players-stats-2024-2025`](https://www.kaggle.com/datasets/hubertsidorowicz/football-players-stats-2024-2025), file `players_data-2024_2025.csv`, downloaded with `kagglehub` | The current-players layer. Column names differ from the archived snapshot, so the loaders map both into one schema |
| **Transfermarkt** (community dataset) | Dated market-value history per player (about 656,000 valuations, through June 2026), player profiles (date of birth, position), clubs and transfers with fees | The CC0-licensed [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) project, downloaded as one DuckDB file | The market-value side of the undervalued score and the outcomes for the backtest. Values are Transfermarkt's crowd-sourced estimates, not transaction prices. The dataset is a community compilation; the underlying data belongs to Transfermarkt |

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
  The xG test split reflects part of a season.
- **FBref is frozen too.** The archived FBref snapshot is no longer updated.
  Its advanced tables hold complete seasons for 2018-19 to 2021-22, and
  2022-23 is only partly there (about two-thirds of the usual player count,
  half for goalkeepers). There is nothing for 2023-24 or later. That is why
  the profile seasons are 2020-21 and 2021-22 rather than the most recent
  ones, and why the player pool is not current. It also helps the backtest:
  a profile built on 2021-22 can be compared with what happened over the
  following four years.
- **The current layer has partial custom xG.** The Understat shot snapshot
  ends around the turn of 2024 to 2025, so custom xG covers only part of the
  2024-25 season. The layer either shows it labelled as partial or uses the
  export's own xG columns; that choice is made in Week 6.
- **Transfermarkt valuations are dated points, not season values.** Each
  player has a few valuations a year, so the pipeline reads the last value
  on or before a chosen date (for example 30 June 2022 for the end of
  2021-22). Coverage is dense for 2020 to 2023 (1,200 to 1,460 players a year
  per league) and thinner for 2024 and 2025 (about 740 to 920), so outcome
  windows use the nearest value within a tolerance.
- **StatsBomb's league data is old.** The full-league open data for these
  leagues is 2015-16, which is why the main model trains on Understat shots
  and StatsBomb serves as a secondary model and a modern holdout.
- **Different features.** Understat has fewer shot features than StatsBomb
  (no freeze-frame or assist-type detail), so the main model is simpler by
  design.

### Data licensing

- **Transfermarkt declares no AI use.** Its `license.xml` prohibits the usage
  type `ai-all` for the whole site, and its `robots.txt` disallows `/ceapi`,
  the path that serves the market-value history. The project therefore does
  not scrape Transfermarkt. It uses the community dataset, whose CC0 label
  does not change the rights Transfermarkt holds in the underlying data.
- **How the data is used.** Transfermarkt values feed a transparent
  percentile formula and a backtest. No model is trained on them, and the
  xG model and the similarity engine do not use them at all.
- **No redistribution.** Raw source data stays local and gitignored. The
  deployed API and dashboard show derived scores and value bands, not tables
  of Transfermarkt or FBref values.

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
- FBref column names carry their table group as a suffix
  (`Tkl_Tackles`, `Prog_Carries`, `PSxG_Expected`), and the same stat name
  appears in several tables (`Int` in both defense and misc). Loaders select
  columns per table and prefix them to avoid collisions.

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
log loss and calibration plots. The profile seasons (2020-21 and 2021-22) sit
inside the training period, so the player-level xG that feeds profiles is
cross-fitted: each season is scored by a model trained without it. The
model's output is compared with
Understat's xG on the same shots. A second model trained on StatsBomb's
richer event features is compared with StatsBomb's own xG, with Leverkusen's
2023-24 season as a modern holdout. The goal isn't to beat the benchmarks;
it's to show the model reasons about the same shots the same way.

**Undervalued-player finder (Weeks 8-9).** Combines a performance
percentile (per-90 output plus the custom xG, weighted by league strength)
against a market-value percentile, using the weights in `config/weights.yaml`.
It flags players who rank high on performance but low on market value
relative to positional peers, then is backtested against what actually
happened next. Profiles come from 2020-21 and 2021-22, with the market value
taken as of the end of each season, and the outcomes come from the
Transfermarkt transfer and valuation history through 2026: a move to a
bigger league or club, and how the player's value changed afterwards. The
exact design is fixed in Weeks 8-9, and its false positives are documented as
carefully as its hits.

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
- `config/seasons.yaml` — the xG training, validation and test seasons, the
  profile seasons (backtest) and the current season, in canonical `YYYY-YYYY`
  form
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
│   │   ├── understat/
│   │   ├── fbref/
│   │   ├── kaggle/
│   │   └── transfermarkt/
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

FBref data (not committed): download `big5_player_standard.rds`,
`_shooting`, `_passing`, `_defense`, `_possession`, `_misc`, `_playing_time`,
`_keepers` and `_keepers_adv` from the `fb_big5_advanced_season_stats`
release of the worldfootballR_data repository into `data/raw/fbref/`, then
convert each with `scripts/convert_rds.py`.

Current-season FBref data (not committed): download
`players_data-2024_2025.csv` from the Kaggle dataset listed above into
`data/raw/kaggle/`.

Transfermarkt data (not committed): download the DuckDB file from the
transfermarkt-datasets project into `data/raw/transfermarkt/`
(`transfermarkt-datasets.duckdb`, about 200 MB).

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

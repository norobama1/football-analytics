# Football Scouting Analytics Platform

A scouting analytics pipeline built around one core idea: don't just consume
someone else's xG number, build the model, then use it as the foundation for
two scouting products — an undervalued-player finder and a similar-player
recommendation engine.

This README documents scope, data, and methodology as of the end of Week 2.
The source loaders, the shared per-90 schema and the Understat-to-FBref player
crosswalk exist; the Transfermarkt match, the master dataset and the models
do not yet.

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
- **Player profiles, similarity, undervalued finder:** 2023-2024, all outfield
  positions plus goalkeepers (with their own feature group). 2022-2023 is the
  validation season: the score's weights and design are chosen there, and
  2023-2024 is scored once with them fixed. 2021-2022 is scored with the same
  fixed weights to follow flagged players for four years
- **Current players layer:** 2024-2025, one full season for all positions, used
  for searching and the demo. It is not part of the backtest
- **xG model:** trained on a longer shot history so it can be evaluated with a
  season-based split (see below)
- Extending coverage later is a config change (`config/leagues.yaml`,
  `config/seasons.yaml`), not a code change.

| xG split   | Seasons                                       | Shots (both leagues) |
| ---------- | --------------------------------------------- | -------------------- |
| Training   | 2017-2018 to 2020-2021                        | ~69,100              |
| Validation | 2021-2022 and 2022-2023                       | ~35,000              |
| Test       | 2023-2024, and 2024-2025 (partial, see below) | ~19,000 and ~8,800   |

## Data sources

| Source                                | What it provides                                                                                                                                                                                                                                                                                                                              | How it's obtained                                                                                                                                                                                                               | Role                                                                                                                                                                                                                                               |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Understat** (shot snapshot)         | Shot-level rows: coordinates, outcome, situation, body part, previous action, player, match, and Understat's own xG. 185,418 shots across both leagues, 2014-15 to 2024-25                                                                                                                                                                    | Archived copy from the [worldfootballR_data](https://github.com/JaseZiv/worldfootballR_data) repository (`data/understat_shots`), converted from `.rds` to CSV with `scripts/convert_rds.py`                                    | Training and evaluation data for the custom xG model. Understat's xG column is a benchmark only, never a model input                                                                                                                               |
| **StatsBomb open data**               | Event data with richer shot features. For these leagues: Premier League and Bundesliga 2015-16, plus Bayer Leverkusen's 2023-24 Bundesliga season                                                                                                                                                                                             | [`statsbombpy`](https://github.com/statsbomb/statsbombpy) against the public open-data competitions                                                                                                                             | Secondary xG model with richer features, benchmarked against StatsBomb's own xG; Leverkusen 2023-24 as a modern holdout                                                                                                                            |
| **FBref** (archived snapshot)         | Player-season stats for the Premier League and Bundesliga: standard, shooting, passing, defense, possession, misc, playing time, goalkeeping and advanced goalkeeping (PSxG). Tackles, interceptions, progressive passes and carries, touches and xAG are all present and complete for 2017-18 to 2023-24. Pressures are not in the files     | Archived copy of the `fb_big5_advanced_season_stats` release in the [worldfootballR_data](https://github.com/JaseZiv/worldfootballR_data) repository (`big5_player_<stat>.rds`), converted to CSV with `scripts/convert_rds.py` | Per-90 features for player profiles. FBref itself removed its advanced stats in January 2026 after Opta ended its arrangement, so a live scrape is not an option                                                                                   |
| **FBref** (2024-25 export)            | A full season of player stats for the Big 5 leagues (267 columns, one row per player and club): defensive actions, progressive passing and carrying, touches, shot and goal creation, xG/xAG, playing time and goalkeeping including PSxG. 574 Premier League and 492 Bundesliga rows; the maximum of 3,420 minutes is a full 38-match season | The Kaggle dataset [`hubertsidorowicz/football-players-stats-2024-2025`](https://www.kaggle.com/datasets/hubertsidorowicz/football-players-stats-2024-2025), file `players_data-2024_2025.csv`, downloaded with `kagglehub`     | The current-players layer. Column names differ from the archived snapshot, so the loaders map both into one schema                                                                                                                                 |
| **Transfermarkt** (community dataset) | Dated market-value history per player (about 656,000 valuations, through June 2026), player profiles (date of birth, position), clubs and transfers with fees                                                                                                                                                                                 | The CC0-licensed [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) project, downloaded as one DuckDB file                                                                                            | The market-value side of the undervalued score and the outcomes for the backtest. Values are Transfermarkt's crowd-sourced estimates, not transaction prices. The dataset is a community compilation; the underlying data belongs to Transfermarkt |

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
  The xG test split therefore reports 2023-24 (complete) separately from
  2024-25.
- **FBref is frozen too.** The release files were last updated in October 2024
  or September 2025, depending on the table. All nine hold complete seasons
  from 2017-18 to 2023-24: player minutes add up to a full league season in
  each. 2024-25 is only a few matchdays old in five of them.
- **The repository also holds older copies.** Files with the same names under
  `data/fb_big5_advanced_statsbomb` stop early in 2022-23 and use StatsBomb's
  counting rules and column names. Only the release files work here.
- **FBref counting rules change after 2021-22.** Between 2021-22 and 2022-23,
  take-on success falls from 0.55 to 0.45 while attempts rise, and
  interceptions fall by 11%. 2021-22 is the only profile season before that
  change, so it is never compared with the others on raw values. Some totals
  still drift (recoveries fall by about a quarter between 2022-23 and 2024-25),
  so scores use percentiles within a season.
- **The backtest has two years of outcomes.** Valuations end in June 2026, two
  years after the 2023-24 season. All three profile seasons are judged over two
  years, so they answer the same question, and 2021-22 is followed for four.
- **Players without a later value are not a random group.** The Transfermarkt
  dataset covers top divisions only, so a player's value stops when his club is
  relegated. With 900 minutes or more, 9.0% of the 2022-23 players and 8.3% of
  the 2023-24 players have no value from the last 12 months before the two-year
  mark. In the cheapest quarter the share is about 25%, and the undervalued
  score looks for cheap players, so dropping them would flatter the result (see
  "Players without a later value").
- **The current layer has partial custom xG.** The Understat shot snapshot
  ends around the turn of 2024 to 2025, so custom xG covers only part of the
  2024-25 season. The layer either shows it labelled as partial or uses the
  export's own xG columns; that choice is made in Week 6.
- **Transfermarkt valuations are dated points, not season values.** Each
  player has a few valuations a year, so the pipeline reads the last value
  on or before a chosen date (for example 30 June 2024 for the end of
  2023-24). Coverage is dense for 2020 to 2023 (1,200 to 1,460 players a year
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
- Understat names contain HTML entities (`N&#039;Golo Kanté`), which are
  decoded. Accents are intact.
- The same FBref player can have different URL endings in different tables
  (`.../3423f250/Raphinha` and `.../3423f250/Raphael-Dias-Belloli`), so tables
  are joined on the eight-character player ID, not on the URL.
- FBref's shot counts leave out penalties while its goal counts include them;
  Understat's include both.
- FBref lists Omar Marmoush under a second player ID for 2022-23 with no
  advanced statistics, so those features are missing for that season.
- FBref column names carry their table group as a suffix
  (`Tkl_Tackles`, `Carries_Carries`, `PSxG_Expected`), and the same stat name
  appears in several tables (`Int` in both defense and misc).
  `config/columns.yaml` names the table and column behind every feature.
- In the 2024-25 export, a bare name belongs to the first table that used it:
  `Fld` is fouls drawn that led to a shot and `Blocks` is own passes blocked.
  The mapping uses `Fld_stats_misc` and `Blocks_stats_defense`.

## Player matching: Understat to FBref

Understat has no birth date, so names are only compared within the same club
and season. Four stages run from strict to loose (manual override, equal
normalised name, shared words, fuzzy spelling), and a pair is accepted only if
neither side has a second candidate.

| Season            | League         | Players matched | Shots matched    |
| ----------------- | -------------- | --------------- | ---------------- |
| 2021-22           | Premier League | 453 of 453      | 9,741 of 9,741   |
| 2021-22           | Bundesliga     | 421 of 421      | 7,918 of 7,918   |
| 2022-23           | Premier League | 467 of 467      | 9,598 of 9,598   |
| 2022-23           | Bundesliga     | 416 of 416      | 7,792 of 7,792   |
| 2023-24           | Premier League | 464 of 464      | 10,474 of 10,474 |
| 2023-24           | Bundesliga     | 417 of 417      | 8,481 of 8,481   |
| 2024-25 (partial) | Premier League | 398 of 398      | 5,196 of 5,196   |
| 2024-25 (partial) | Bundesliga     | 344 of 344      | 3,597 of 3,597   |

The automatic stages match 3,342 of the 3,380 player-seasons (98.9%); the other
38 come from `config/player_overrides.yaml`. The matching never looks at
statistics, so they serve as an independent check on the three snapshot
seasons: goal totals agree for 2,622 of 2,627 outfield player-seasons, and
non-penalty shot totals are within one for 99.2%.

## Methodology plan

**Custom xG model (Weeks 4-5).** Binary classification of whether a shot is a
goal, trained on Understat shots for 2017-18 to 2020-21. Features: shot
distance and angle derived from the pitch coordinates, situation (open play,
corner, set piece, free kick), body part, previous action (rare categories
grouped), and minute. Penalties are modeled separately with a conversion rate
estimated from the training data, since they behave nothing like open-play
shots. The final score and Understat's xG are never features: the first
leaks the outcome and the second is the benchmark. Evaluation is by season,
never random: validate on 2021-22 and 2022-23, test on 2023-24 and the
available part of 2024-25, scored with Brier score, log loss and calibration
plots. All profile seasons come after the training period, so player-level xG
is out of sample without cross-fitting, and the config rejects a profile season
that is also a training season. The model's output is compared with
Understat's xG on the same shots. A second model trained on StatsBomb's
richer event features is compared with StatsBomb's own xG, with Leverkusen's
2023-24 season as a modern holdout. The goal isn't to beat the benchmarks;
it's to show the model reasons about the same shots the same way.

**Undervalued-player finder (Weeks 8-9).** Combines a performance
percentile (per-90 output plus the custom xG, weighted by league strength)
against a market-value percentile, using the weights in `config/weights.yaml`.
It flags players who rank high on performance but low on market value
relative to positional peers, then is backtested against what actually
happened next. Weights and design are chosen on 2022-23 and then
applied unchanged to 2023-24, with the market value taken as of the end of each
season. Outcomes come from the following two years of Transfermarkt transfers
and valuations: a move to a bigger league or club, and how the player's value
changed afterwards. 2021-22 is scored with the same weights and followed for
four years. It is supporting evidence, because it comes before the season the
weights were chosen on and shares many players with it. The exact design is
fixed in Weeks 8-9, and its false positives are documented as carefully as its
hits.

**Players without a later value.** Every player stays in the backtest with one
outcome status: later value known, left the covered leagues, retired or without
a club, still active but no recent value, or unknown. Players who died are
excluded. Three rules follow:

1. The main measure is a yes/no question that every player can answer: did his
   value grow more than that of similar players (position, age, starting
   value)? No later value counts as "no", because most of these players left
   the top divisions.
2. Results are also shown without the missing players and with a best and a
   worst case for them. A conclusion that changes between these versions is
   reported as uncertain.
3. The missing share is reported for flagged players and for every baseline,
   since a method that flags more players who later disappear is a worse method.

The value stored in a transfer record does not fill the gap: in every case
checked it repeats the player's last known valuation.

**Similar-player engine (Week 7).** Position-specific feature vectors (a
striker's vector isn't a center-back's) combined via the group weights in
`config/weights.yaml`, compared with KNN/cosine similarity. Supports filters
for age, budget, and league so results are scouting-relevant, not just
statistically similar.

Entity resolution across sources (matching the same player by name, birth
date, and club/season) is the main technical risk in Weeks 2-3 and is called
out explicitly rather than assumed to be trivial.

## Config system

Nothing about leagues, seasons, or feature weights is hardcoded. The YAML
files below are loaded and validated through `src/scouting/config.py`:

- `config/leagues.yaml` — which leagues are in scope, plus the per-source
  identifiers each loader needs (FBref competition ID, Understat league name
  and shot-file name, Transfermarkt competition code)
- `config/seasons.yaml` — the xG training, validation and test seasons, the
  profile seasons (backtest) and the current season, in canonical `YYYY-YYYY`
  form
- `config/weights.yaml` — the feature weights behind the undervalued score
  and the similarity vector, so changing them later (once the Week 8-9
  backtest justifies it) doesn't touch model code
- `config/columns.yaml` — every feature with its column in each FBref file
- `config/clubs.yaml` — canonical club names and each source's spellings
- `config/player_overrides.yaml` — manual Understat-to-FBref matches
- `config/pipeline.yaml` — data paths and the fuzzy-matching threshold

`load_config()` validates on load: league codes must be unique, seasons must
be `YYYY-YYYY` with consecutive years, the xG seasons must run chronologically
(training, then validation, then test) with no overlap, and each weight group
must sum to 1.0. Club spellings must be unique within a league. A malformed config fails immediately with a specific error
instead of silently producing wrong results three pipeline stages later.

## Repo structure

```
football-analytics/
├── config/                 # see "Config system"
├── scripts/
│   ├── convert_rds.py      # one-time .rds -> CSV conversion
│   └── build_interim.py    # raw files -> cleaned data and crosswalk
├── src/scouting/
│   ├── config.py           # typed, validated config
│   ├── sources/            # one loader per source
│   │   ├── understat.py
│   │   ├── fbref.py
│   │   ├── fbref_export.py
│   │   └── transfermarkt.py
│   ├── features.py         # shared per-90 schema
│   ├── names.py            # name normalisation
│   ├── clubs.py            # club crosswalk
│   └── crosswalk.py        # Understat-to-FBref player matching
├── tests/
├── data/
│   ├── raw/                # source files and converted CSVs, gitignored
│   ├── interim/            # cleaned sources and crosswalk, gitignored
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

FBref data (not committed): take the nine tables from the
`fb_big5_advanced_season_stats` release, not from the repository's `data/`
folder, which holds older versions under the same names:

```bash
mkdir -p data/raw/fbref
for t in standard shooting passing defense possession misc playing_time keepers keepers_adv; do
  curl -fL -o data/raw/fbref/big5_player_$t.rds \
    https://github.com/JaseZiv/worldfootballR_data/releases/download/fb_big5_advanced_season_stats/big5_player_$t.rds
  python scripts/convert_rds.py data/raw/fbref/big5_player_$t.rds
done
```

Current-season FBref data (not committed): download
`players_data-2024_2025.csv` from the Kaggle dataset listed above into
`data/raw/kaggle/`.

Transfermarkt data (not committed): download the DuckDB file from the
transfermarkt-datasets project into `data/raw/transfermarkt/`
(`transfermarkt-datasets.duckdb`, about 200 MB).

Then build the cleaned datasets and print the match rates:

```bash
python scripts/build_interim.py
```

## Roadmap

| Week | Focus                                                                  | Status      |
| ---- | ---------------------------------------------------------------------- | ----------- |
| 1    | Setup, scoping, data-source confirmation                               | Done        |
| 2-3  | Data foundation: loaders, cleaning, entity resolution, unified dataset | Week 2 done |
| 4-5  | Custom xG model: build + validate                                      | Not started |
| 6    | Merge xG into player profiles, league-strength weighting               | Not started |
| 7    | Similar-player engine                                                  | Not started |
| 8-9  | Undervalued-player finder + backtesting                                | Not started |
| 10   | FastAPI backend                                                        | Not started |
| 11   | Power BI dashboard                                                     | Not started |
| 12   | Deployment & packaging                                                 | Not started |
| 13   | Resume/interview prep                                                  | Not started |

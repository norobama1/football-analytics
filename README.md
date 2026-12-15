# Football Scouting Analytics Platform

A scouting analytics pipeline built around one core idea: don't just consume
someone else's xG number, build the model, then use it as the foundation for
two scouting products — an undervalued-player finder and a similar-player
recommendation engine.

This README documents scope and methodology as of Week 1 (setup only). No
model or pipeline code exists yet; that starts in Week 2.

## Why a custom xG model

Every football analytics portfolio project cites Understat's xG. Building
the model from shot-event data (shot location, angle, distance, body part,
assist type, situation) and validating it against Understat's numbers is the
credibility layer everything else sits on: it shows the underlying modeling
skill instead of just consuming someone else's output, and it means the
undervalued-player score and the similarity vectors are built from a metric
this project actually understands end to end.

## Architecture

```
FBref, Understat, Transfermarkt, StatsBomb (raw sources)
        |
        v
cleaned player-season master dataset (entity-resolved across sources)
        |
        v
custom xG model (trained on StatsBomb shot events, validated vs. Understat)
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
- **Seasons:** 2023-2024, 2024-2025
- Scope is intentionally narrow so the full pipeline works end to end before
  adding leagues or seasons. Extending coverage later is a config change
  (`config/leagues.yaml`, `config/seasons.yaml`), not a code change.

## Data sources

| Source | What it provides | How it's obtained | Notes |
|---|---|---|---|
| **StatsBomb open data** | Shot-level event data (location, body part, situation, assist type) for the custom xG model | [`statsbombpy`](https://github.com/statsbomb/statsbombpy) against the public open-data competitions | Free, licensed for non-commercial/research use; coverage is limited to the competitions StatsBomb has released, which constrains which league-seasons can have a StatsBomb-trained xG component vs. a features-only approximation |
| **FBref** | Per-90 player stats (shooting, passing, defense, possession) for player profiles | Scraped (`requests` + `BeautifulSoup`, or `soccerdata`) | Respect FBref's rate limits (their site asks for a delay between requests); no bulk API |
| **Understat** | Shot-level data and their own xG, used purely as a validation benchmark for the custom model | Scraped or via [`understat`](https://github.com/amosbastian/understat) | Not used as a feature source — using it as an input would defeat the point of building a custom model |
| **Transfermarkt** | Market values, transfer history, age, contract data | Scraped (`requests` + `BeautifulSoup`) | Market value estimates are Transfermarkt's own crowd-sourced figures, not transaction data — documented as a known limitation of the undervalued-player finder, not hidden |

Entity resolution across these four sources (matching the same player by
name, birth date, and club/season) is the main technical risk in Weeks 2-3
and is called out explicitly in the roadmap rather than assumed to be
trivial.

## Methodology plan

**Custom xG model (Weeks 4-5).** Trained on StatsBomb shot events using
shot distance, angle, body part, situation (open play / set piece /
penalty), and assist type as features. Validated with a season-based
train/test split (not a random split, to avoid leaking a player's own
season-long shooting form across the split) and scored with Brier score and
calibration plots. The custom model's shot-level xG is then compared against
Understat's, season by season, as a sanity check — the goal isn't to beat
Understat, it's to show the model reasons about the same events the same
way.

**Undervalued-player finder (Weeks 8-9).** Combines a performance
percentile (built from per-90 output and the custom xG model, weighted by
league strength) against a market-value percentile, using the weights in
`config/weights.yaml`. Flags players who rank high on performance but low on
market value relative to positional peers. Backtested against what actually
happened next (a transfer to a bigger league, a first senior call-up) —
this is the headline result, so the backtest methodology and its false
positives get documented as carefully as the hits.

**Similar-player engine (Week 7).** Position-specific feature vectors (a
striker's vector isn't a center-back's) combined via the group weights in
`config/weights.yaml`, compared with KNN/cosine similarity. Supports filters
for age, budget, and league so results are scouting-relevant, not just
statistically similar.

## Config system

Nothing about leagues, seasons, or feature weights is hardcoded. Three YAML
files, loaded and validated through `src/scouting/config.py`:

- `config/leagues.yaml` — which leagues are in scope, plus the per-source
  identifiers each scraper needs (FBref competition ID, Understat league
  name, Transfermarkt competition code)
- `config/seasons.yaml` — which seasons are in scope, in canonical
  `YYYY-YYYY` form
- `config/weights.yaml` — the feature weights behind the undervalued score
  and the similarity vector, so changing them later (once the Week 8-9
  backtest justifies it) doesn't touch model code

`load_config()` validates on load: league codes must be unique, seasons must
be in `YYYY-YYYY` format with consecutive years, and each weight group must
sum to 1.0. A malformed config fails immediately with a specific error
instead of silently producing wrong results three pipeline stages later.

## Repo structure

```
football-scouting-analytics/
├── config/
│   ├── leagues.yaml
│   ├── seasons.yaml
│   └── weights.yaml
├── src/scouting/
│   ├── __init__.py
│   └── config.py
├── tests/
│   └── test_config.py
├── data/
│   ├── raw/            # untouched scraper output, gitignored
│   ├── interim/        # entity-resolved, pre-merge, gitignored
│   └── processed/      # final player-season master dataset, gitignored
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
pytest                             # confirms the config system loads and validates
```

## Roadmap

| Week | Focus | Status |
|---|---|---|
| 1 | Setup & scoping | Done |
| 2-3 | Data foundation: scrapers, entity resolution, unified dataset | Not started |
| 4-5 | Custom xG model: build + validate | Not started |
| 6 | Merge xG into player profiles, league-strength weighting | Not started |
| 7 | Similar-player engine | Not started |
| 8-9 | Undervalued-player finder + backtesting | Not started |
| 10 | FastAPI backend | Not started |
| 11 | Power BI dashboard | Not started |
| 12 | Deployment & packaging | Not started |
| 13 | Resume/interview prep | Not started |

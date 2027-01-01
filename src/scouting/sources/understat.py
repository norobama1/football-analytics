"""Understat shots: load, clean, and aggregate per player, club and season."""

import html

import pandas as pd

from scouting.clubs import canonical_clubs
from scouting.config import Config

TEXT_COLUMNS = ["player", "player_assisted", "home_team", "away_team"]
ID_COLUMNS = {"id": "shot_id", "match_id": "match_id", "player_id": "understat_id"}
OUTPUT_COLUMNS = [
    "shot_id", "match_id", "date", "season", "league", "understat_id", "player", "team",
    "opponent", "is_home", "minute", "x", "y", "situation", "body_part", "last_action",
    "player_assisted", "result", "is_goal", "is_penalty", "understat_xg",
]  # fmt: skip


def load_shots(config: Config) -> pd.DataFrame:
    """Read and clean the shot files of every configured league."""
    frames = []
    for league in config.leagues:
        path = config.paths.understat_dir / league.understat_shots_file
        # keep_default_na=False: "None" is a real lastAction category, and
        # pandas would otherwise read it as a missing value.
        raw = pd.read_csv(path, keep_default_na=False)
        frames.append(clean_shots(raw, league.code))
    return pd.concat(frames, ignore_index=True)


def clean_shots(raw: pd.DataFrame, league_code: str) -> pd.DataFrame:
    """Return one row per attempt at goal.

    The final score is dropped here because it leaks the outcome. Understat's
    own xG is renamed so that it is never mistaken for this project's model.
    """
    shots = raw[raw["result"] != "OwnGoal"].copy()
    venue = shots["h_a"].where(shots["h_a"] != "", shots["home_away"])
    if not venue.isin(["h", "a"]).all():
        raise ValueError("shots without a home/away flag")
    for column in TEXT_COLUMNS:
        shots[column] = shots[column].map(html.unescape)
    for source, target in ID_COLUMNS.items():
        shots[target] = shots[source].astype("int64")
    start_year = shots["season"].astype("int64")
    is_home = venue == "h"
    shots = shots.assign(
        league=league_code,
        season=start_year.astype(str) + "-" + (start_year + 1).astype(str),
        date=pd.to_datetime(shots["date"]),
        minute=shots["minute"].astype("int64"),
        is_home=is_home,
        team=shots["home_team"].where(is_home, shots["away_team"]),
        opponent=shots["away_team"].where(is_home, shots["home_team"]),
        is_goal=shots["result"] == "Goal",
        is_penalty=shots["situation"] == "Penalty",
    )
    shots = shots.rename(
        columns={
            "X": "x",
            "Y": "y",
            "xG": "understat_xg",
            "shotType": "body_part",
            "lastAction": "last_action",
        }
    )
    return shots[OUTPUT_COLUMNS].reset_index(drop=True)


def player_seasons(shots: pd.DataFrame, seasons: list[str], config: Config) -> pd.DataFrame:
    """Shot and goal totals per player, club and season, for matching to FBref."""
    selected = shots[shots["season"].isin(seasons)]
    selected = selected.assign(
        club=canonical_clubs(selected["league"], selected["team"], config)
    )
    return selected.groupby(
        ["season", "league", "club", "understat_id"], as_index=False
    ).agg(
        understat_player=("player", "last"),
        understat_shots=("shot_id", "size"),
        understat_goals=("is_goal", "sum"),
    )

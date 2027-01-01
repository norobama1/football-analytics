"""FBref archived snapshot: the backtest seasons, one CSV per statistics table."""

from functools import reduce

import pandas as pd

from scouting.clubs import canonical_clubs
from scouting.config import Config, FeatureGroup, season_start_year
from scouting.features import build_features

KEY = ["Season_End_Year", "Comp", "fbref_id", "Squad"]
DESCRIPTIVE = ["Player", "Pos", "Born"]


def load_profiles(config: Config, group: FeatureGroup) -> pd.DataFrame:
    """Return per-90 profiles for one feature group and the snapshot seasons."""
    sources = {"minutes": group.minutes, **group.counts}
    columns_by_table: dict[str, dict[str, str]] = {}
    for feature, source in sources.items():
        columns_by_table.setdefault(source.fbref_table, {})[source.fbref_column] = feature

    tables = {
        name: pd.read_csv(
            config.paths.fbref_dir / f"big5_player_{name}.csv",
            usecols=[*KEY[:2], "Squad", "Url", *DESCRIPTIVE, *columns],
        )
        for name, columns in columns_by_table.items()
    }
    return combine_tables(tables, columns_by_table, config, group)


def combine_tables(
    tables: dict[str, pd.DataFrame],
    columns_by_table: dict[str, dict[str, str]],
    config: Config,
    group: FeatureGroup,
) -> pd.DataFrame:
    """Join the tables one-to-one and build the shared schema.

    The join uses the player ID inside the URL. The full URL is not a safe key:
    its readable ending differs between tables for the same player.
    """
    end_years = {season_start_year(season) + 1: season for season in config.seasons.snapshot}
    leagues = {league.name: league.code for league in config.leagues}
    base_table = group.minutes.fbref_table

    selected = []
    for name, table in tables.items():
        rows = table[table["Season_End_Year"].isin(end_years) & table["Comp"].isin(leagues)]
        rows = rows.assign(fbref_id=rows["Url"].str.extract(r"/players/([0-9a-f]{8})/")[0])
        rows = rows.rename(columns=columns_by_table[name])
        kept = KEY + (DESCRIPTIVE if name == base_table else [])
        selected.append((name, rows[kept + list(columns_by_table[name].values())]))

    selected.sort(key=lambda item: item[0] != base_table)
    frames = [frame for _, frame in selected]
    merged = reduce(
        lambda left, right: left.merge(right, on=KEY, how="left", validate="one_to_one"), frames
    )
    is_goalkeeper = merged["Pos"] == "GK"
    merged = merged[is_goalkeeper if group is config.columns.goalkeeper else ~is_goalkeeper]
    league = merged["Comp"].map(leagues)
    totals = merged.assign(
        season=merged["Season_End_Year"].map(end_years),
        league=league,
        club=canonical_clubs(league, merged["Squad"], config),
        player=merged["Player"],
        born=merged["Born"].astype("Int64"),
        position=merged["Pos"],
    )
    return build_features(totals, group)

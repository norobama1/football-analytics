"""FBref 2024-25 export (Kaggle): the current-players layer, one wide CSV."""

import pandas as pd

from scouting.clubs import canonical_clubs
from scouting.config import Config, FeatureGroup
from scouting.features import build_features

DESCRIPTIVE = ["Player", "Squad", "Comp", "Pos", "Born"]


def load_profiles(config: Config, group: FeatureGroup) -> pd.DataFrame:
    """Return per-90 profiles for one feature group and the current season."""
    raw = pd.read_csv(config.paths.fbref_export_file)
    return to_profiles(raw, config, group)


def to_profiles(raw: pd.DataFrame, config: Config, group: FeatureGroup) -> pd.DataFrame:
    """Map the export's columns to the shared schema.

    The file has no player ID, so fbref_id is missing. Player, club and season
    identify a row.
    """
    [season] = config.seasons.current
    leagues = {league.fbref_export_name: league.code for league in config.leagues}
    sources = {"minutes": group.minutes, **group.counts}
    is_goalkeeper = raw["Pos"] == "GK"
    in_group = is_goalkeeper if group is config.columns.goalkeeper else ~is_goalkeeper
    rows = raw[raw["Comp"].isin(leagues) & in_group]

    totals = rows[[source.export for source in sources.values()]].set_axis(list(sources), axis=1)
    league = rows["Comp"].map(leagues)
    totals = totals.assign(
        season=season,
        league=league,
        club=canonical_clubs(league, rows["Squad"], config),
        player=rows["Player"],
        fbref_id=None,
        born=rows["Born"].astype("Int64"),
        position=rows["Pos"],
    )
    return build_features(totals, group)

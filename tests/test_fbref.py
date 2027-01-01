"""Tests for the shared schema: both FBref sources, per-90 rates and ratios."""

import pandas as pd
import pytest

from scouting.config import FeatureGroup
from scouting.features import build_features
from scouting.sources.fbref import combine_tables
from scouting.sources.fbref_export import to_profiles

GROUP = FeatureGroup(
    minutes={"fbref": "standard.Min_Playing", "export": "Min"},
    counts={
        "shots": {"fbref": "standard.Sh", "export": "Sh"},
        "shots_on_target": {"fbref": "standard.SoT", "export": "SoT"},
        "interceptions": {"fbref": "defense.Int", "export": "Int"},
    },
    ratios={"shot_accuracy": ("shots_on_target", "shots")},
)
COLUMNS_BY_TABLE = {
    "standard": {"Min_Playing": "minutes", "Sh": "shots", "SoT": "shots_on_target"},
    "defense": {"Int": "interceptions"},
}


def _snapshot_row(slug="Raphinha", **overrides):
    return {
        "Season_End_Year": 2023,
        "Comp": "Premier League",
        "Squad": "Leeds United",
        "Url": f"https://fbref.com/en/players/3423f250/{slug}",
        "Player": "Raphinha",
        "Pos": "FW",
        "Born": 1996.0,
        **overrides,
    }


def _tables(**overrides):
    return {
        "defense": pd.DataFrame([_snapshot_row("Raphael-Dias-Belloli", Int=9, **overrides)]),
        "standard": pd.DataFrame(
            [_snapshot_row(Min_Playing=900, Sh=20, SoT=5, **overrides)]
        ),
    }


def test_tables_join_on_player_id_when_url_endings_differ(config):
    profile = combine_tables(_tables(), COLUMNS_BY_TABLE, config, GROUP).iloc[0]
    assert profile["fbref_id"] == "3423f250"
    assert profile["interceptions_per90"] == pytest.approx(0.9)
    assert profile["season"] == "2022-2023"


@pytest.mark.parametrize(
    "overrides", [{"Season_End_Year": 2019}, {"Comp": "Serie A"}, {"Pos": "GK"}]
)
def test_rows_outside_scope_are_excluded(config, overrides):
    assert combine_tables(_tables(**overrides), COLUMNS_BY_TABLE, config, GROUP).empty


def test_duplicate_player_rows_are_rejected(config):
    tables = _tables()
    tables["defense"] = pd.concat([tables["defense"]] * 2)
    with pytest.raises(pd.errors.MergeError):
        combine_tables(tables, COLUMNS_BY_TABLE, config, GROUP)


def test_both_sources_share_one_schema(config):
    export = pd.DataFrame(
        [
            {
                "Player": "Cole Palmer", "Squad": "Chelsea", "Comp": "eng Premier League",
                "Pos": "MF", "Born": 2002.0, "Min": 1800, "Sh": 40, "SoT": 10, "Int": 4,
            }
        ]
    )  # fmt: skip
    current = to_profiles(export, config, GROUP)
    snapshot = combine_tables(_tables(), COLUMNS_BY_TABLE, config, GROUP)
    assert current.columns.tolist() == snapshot.columns.tolist()
    assert current.loc[0, "shots_per90"] == pytest.approx(2.0)
    assert current.loc[0, "season"] == "2024-2025"


def test_zero_denominators_give_missing_values():
    totals = pd.DataFrame(
        {
            "season": "2021-2022", "league": "EPL", "club": "Arsenal", "player": ["A", "B"],
            "fbref_id": ["a", "b"], "born": [2000, 2001], "position": "DF", "minutes": [90, 0],
            "shots": [0, 0], "shots_on_target": [0, 0], "interceptions": [1, 0],
        }
    )  # fmt: skip
    profiles = build_features(totals, GROUP)
    assert profiles["shot_accuracy"].isna().all()
    assert profiles["shots_per90"].tolist()[0] == 0
    assert pd.isna(profiles.loc[1, "shots_per90"])

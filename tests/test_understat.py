"""Tests for the Understat cleaning rules."""

import io

import pandas as pd
import pytest

from scouting.sources.understat import clean_shots, player_seasons

CSV = """id,minute,result,X,Y,xG,player,h_a,player_id,situation,season,shotType,match_id,home_team,away_team,home_goals,away_goals,date,player_assisted,lastAction,home_away
1.0,12.0,Goal,0.9,0.5,0.4,N&#039;Golo Kanté,h,10.0,OpenPlay,2020.0,RightFoot,100.0,Chelsea,Leeds,1.0,0.0,2020-12-05 20:00:00,,None,
2.0,30.0,OwnGoal,0.1,0.5,0.0,Liam Cooper,a,11.0,OpenPlay,2020.0,RightFoot,100.0,Chelsea,Leeds,1.0,0.0,2020-12-05 20:00:00,,None,
3.0,55.0,SavedShot,0.88,0.5,0.76,Patrick Bamford,,12.0,Penalty,2020.0,LeftFoot,100.0,Chelsea,Leeds,1.0,0.0,2020-12-05 20:00:00,,Standard,a
"""


@pytest.fixture
def raw():
    return pd.read_csv(io.StringIO(CSV), keep_default_na=False)


def test_own_goals_are_removed(raw):
    assert clean_shots(raw, "EPL")["shot_id"].tolist() == [1, 3]


def test_split_venue_columns_become_one_flag_and_set_the_team(raw):
    shots = clean_shots(raw, "EPL")
    assert shots["is_home"].tolist() == [True, False]
    assert shots["team"].tolist() == ["Chelsea", "Leeds"]
    assert shots["opponent"].tolist() == ["Leeds", "Chelsea"]


def test_missing_venue_is_an_error(raw):
    raw.loc[0, "h_a"] = ""
    with pytest.raises(ValueError, match="home/away"):
        clean_shots(raw, "EPL")


def test_none_stays_a_category_and_entities_are_decoded(raw):
    first = clean_shots(raw, "EPL").iloc[0]
    assert first["last_action"] == "None"
    assert first["player"] == "N'Golo Kanté"


def test_types_season_and_flags(raw):
    shots = clean_shots(raw, "EPL")
    assert shots["understat_id"].dtype == "int64"
    assert shots["season"].unique().tolist() == ["2020-2021"]
    assert shots["is_goal"].tolist() == [True, False]
    assert shots["is_penalty"].tolist() == [False, True]


def test_final_score_never_reaches_the_cleaned_shots(raw):
    assert not {"home_goals", "away_goals", "xG"} & set(clean_shots(raw, "EPL").columns)


def test_player_seasons_use_canonical_clubs(raw, config):
    totals = player_seasons(clean_shots(raw, "EPL"), ["2020-2021"], config)
    assert set(totals["club"]) == {"Chelsea", "Leeds United"}
    assert totals["understat_goals"].sum() == 1

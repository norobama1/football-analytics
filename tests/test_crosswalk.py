"""Tests for the Understat to FBref matching stages."""

import pandas as pd
import pytest

from scouting.crosswalk import match_players, match_rates


def _understat(*players, club="Arsenal"):
    return pd.DataFrame(
        [
            {
                "season": "2021-2022", "league": "EPL", "club": club, "understat_id": player_id,
                "understat_player": name, "understat_shots": 10, "understat_goals": 1,
            }
            for player_id, name in players
        ]
    )  # fmt: skip


def _fbref(*names, club="Arsenal"):
    return pd.DataFrame(
        [
            {
                "season": "2021-2022", "league": "EPL", "club": club, "player": name,
                "fbref_id": f"id-{name}", "born": 1998,
            }
            for name in names
        ]
    )  # fmt: skip


@pytest.mark.parametrize(
    ("understat_name", "fbref_name", "method"),
    [
        ("Martin Odegaard", "Martin Ødegaard", "exact"),
        ("Hee-Chan Hwang", "Hwang Hee-chan", "tokens"),
        ("Matthew Cash", "Matty Cash", "fuzzy"),
    ],
)
def test_each_automatic_stage(config, understat_name, fbref_name, method):
    row = match_players(_understat((1, understat_name)), _fbref(fbref_name), config).iloc[0]
    assert (row["player"], row["method"]) == (fbref_name, method)


def test_override_links_names_with_nothing_in_common(config):
    row = match_players(_understat((6030, "Zanka")), _fbref("Mathias Jørgensen"), config).iloc[0]
    assert (row["player"], row["method"]) == ("Mathias Jørgensen", "override")


def test_exact_match_is_taken_before_a_looser_candidate(config):
    players = _understat((1, "Gabriel"), (2, "Gabriel Jesus"))
    matched = match_players(players, _fbref("Gabriel Jesus", "Gabriel Magalhães"), config)
    assert matched["player"].tolist() == ["Gabriel Magalhães", "Gabriel Jesus"]


def test_ambiguous_names_stay_unmatched(config):
    squad = _fbref("Gabriel Magalhães", "Gabriel Martinelli")
    row = match_players(_understat((1, "Gabriel")), squad, config).iloc[0]
    assert pd.isna(row["method"])


def test_same_name_at_another_club_is_never_matched(config):
    squad = _fbref("Danilo", club="Nottingham Forest")
    row = match_players(_understat((1, "Danilo")), squad, config).iloc[0]
    assert pd.isna(row["player"])


def test_match_rates_count_players_and_shots(config):
    players = _understat((1, "Bukayo Saka"), (2, "Somebody Else"))
    rates = match_rates(match_players(players, _fbref("Bukayo Saka"), config)).iloc[0]
    assert (rates["player_rate"], rates["shot_rate"]) == (0.5, 0.5)

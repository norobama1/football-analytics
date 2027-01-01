"""Tests for the config loader.

Covers the real config files loading cleanly, plus the validation rules that
matter most in a config-driven pipeline: no duplicate league codes, seasons in
the canonical format, chronological non-overlapping xG splits, and each weight
group summing to 1.0.
"""

import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from scouting.config import FeatureGroup, load_config, season_start_year

REPO_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


def test_real_config_loads_and_validates():
    config = load_config(REPO_CONFIG_DIR)
    assert {league.code for league in config.leagues} == {"EPL", "BL1"}
    assert config.seasons.xg_training == [
        "2017-2018",
        "2018-2019",
        "2019-2020",
        "2020-2021",
    ]
    assert config.seasons.xg_validation == ["2021-2022", "2022-2023"]
    assert config.seasons.xg_test == ["2023-2024", "2024-2025"]
    assert config.seasons.snapshot == ["2021-2022", "2022-2023", "2023-2024"]
    assert config.seasons.current == ["2024-2025"]


def test_league_by_code():
    config = load_config(REPO_CONFIG_DIR)
    league = config.league_by_code("BL1")
    assert league.name == "Bundesliga"
    assert league.understat_shots_file == "bundesliga_shot_data.csv"
    with pytest.raises(KeyError):
        config.league_by_code("LA_LIGA")


def test_season_start_year():
    assert season_start_year("2023-2024") == 2023


def test_duplicate_league_codes_rejected(tmp_path):
    _write_config_dir(
        tmp_path,
        leagues=[_league(code="EPL"), _league(code="EPL", name="Duplicate")],
    )
    with pytest.raises(ValidationError, match="duplicate league codes"):
        load_config(tmp_path)


def test_malformed_season_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(profile=["2023/2024"]))
    with pytest.raises(ValidationError, match="YYYY-YYYY"):
        load_config(tmp_path)


def test_malformed_current_season_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(current=["2024/2025"]))
    with pytest.raises(ValidationError, match="YYYY-YYYY"):
        load_config(tmp_path)


def test_non_consecutive_season_years_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(xg_test=["2024-2026"]))
    with pytest.raises(ValidationError, match="consecutive"):
        load_config(tmp_path)


def test_profile_season_cannot_double_as_its_own_validation(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(profile_validation=["2023-2024"]))
    with pytest.raises(ValidationError, match="must come before"):
        load_config(tmp_path)


def test_profile_season_in_xg_training_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(profile_followup=["2020-2021"]))
    with pytest.raises(ValidationError, match="must not be xg_training"):
        load_config(tmp_path)


def test_empty_season_list_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(xg_validation=[]))
    with pytest.raises(ValidationError, match="at least 1 item"):
        load_config(tmp_path)


def test_overlapping_xg_splits_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=_seasons(xg_validation=["2020-2021"]))
    with pytest.raises(ValidationError, match="chronological"):
        load_config(tmp_path)


def test_out_of_order_xg_splits_rejected(tmp_path):
    _write_config_dir(
        tmp_path,
        seasons=_seasons(xg_validation=["2024-2025"], xg_test=["2023-2024"]),
    )
    with pytest.raises(ValidationError, match="chronological"):
        load_config(tmp_path)


def test_unbalanced_undervalued_weights_rejected(tmp_path):
    _write_config_dir(
        tmp_path,
        weights={
            "undervalued_score": {"performance_weight": 0.7, "market_value_weight": 0.7},
            "similarity_engine": _default_similarity_weights(),
        },
    )
    with pytest.raises(ValidationError, match="must sum to 1.0"):
        load_config(tmp_path)


def test_unbalanced_similarity_weights_rejected(tmp_path):
    _write_config_dir(
        tmp_path,
        weights={
            "undervalued_score": {"performance_weight": 0.6, "market_value_weight": 0.4},
            "similarity_engine": {
                "attacking_output_weight": 0.5,
                "defensive_output_weight": 0.5,
                "possession_passing_weight": 0.5,
                "age_proximity_weight": 0.5,
            },
        },
    )
    with pytest.raises(ValidationError, match="must sum to 1.0"):
        load_config(tmp_path)


def test_club_spelling_used_twice_rejected(tmp_path):
    clubs = {"EPL": [{"name": "Wolves"}, {"name": "Wolverhampton", "aliases": ["Wolves"]}]}
    _write_config_dir(tmp_path, clubs=clubs)
    with pytest.raises(ValidationError, match="used twice"):
        load_config(tmp_path)


def test_ratio_on_unknown_count_rejected():
    source = {"fbref": "standard.Min_Playing", "export": "Min"}
    with pytest.raises(ValidationError, match="unknown counts"):
        FeatureGroup(minutes=source, counts={"shots": source}, ratios={"x": ("goals", "shots")})


def _league(code: str = "EPL", name: str = "Premier League") -> dict:
    return {
        "code": code,
        "name": name,
        "country": "England",
        "fbref_id": 9,
        "understat_name": "EPL",
        "understat_shots_file": "epl_shot_data.csv",
        "fbref_export_name": "eng Premier League",
        "transfermarkt_code": "GB1",
    }


def _seasons(**overrides) -> dict:
    seasons = {
        "xg_training": ["2019-2020", "2020-2021"],
        "xg_validation": ["2023-2024"],
        "xg_test": ["2024-2025"],
        "profile_followup": ["2021-2022"],
        "profile_validation": ["2022-2023"],
        "profile": ["2023-2024"],
        "current": ["2024-2025"],
    }
    return {**seasons, **overrides}


def _default_similarity_weights() -> dict:
    return {
        "attacking_output_weight": 0.35,
        "defensive_output_weight": 0.25,
        "possession_passing_weight": 0.25,
        "age_proximity_weight": 0.15,
    }


def _default_weights() -> dict:
    return {
        "undervalued_score": {"performance_weight": 0.6, "market_value_weight": 0.4},
        "similarity_engine": _default_similarity_weights(),
    }


def _write_config_dir(tmp_path, leagues=None, seasons=None, weights=None, clubs=None):
    for name in ("pipeline.yaml", "columns.yaml", "clubs.yaml", "player_overrides.yaml"):
        shutil.copy(REPO_CONFIG_DIR / name, tmp_path / name)
    if clubs:
        (tmp_path / "clubs.yaml").write_text(yaml.safe_dump(clubs))
    (tmp_path / "leagues.yaml").write_text(
        yaml.safe_dump({"leagues": leagues or [_league()]})
    )
    (tmp_path / "seasons.yaml").write_text(yaml.safe_dump(seasons or _seasons()))
    (tmp_path / "weights.yaml").write_text(
        yaml.safe_dump(weights or _default_weights())
    )

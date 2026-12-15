"""Tests for the config loader.

Covers the real config files loading cleanly, plus the validation rules that
matter most in a config-driven pipeline: no duplicate league codes, seasons
in the canonical format, and each weight group summing to 1.0.
"""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from scouting.config import load_config

REPO_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


def test_real_config_loads_and_validates():
    config = load_config(REPO_CONFIG_DIR)
    assert {league.code for league in config.leagues} == {"EPL", "BL1"}
    assert config.seasons == ["2023-2024", "2024-2025"]


def test_league_by_code():
    config = load_config(REPO_CONFIG_DIR)
    assert config.league_by_code("EPL").name == "Premier League"
    with pytest.raises(KeyError):
        config.league_by_code("LA_LIGA")


def test_season_start_year():
    config = load_config(REPO_CONFIG_DIR)
    assert config.season_start_year("2023-2024") == 2023


def test_duplicate_league_codes_rejected(tmp_path):
    _write_config_dir(
        tmp_path,
        leagues=[
            _league(code="EPL"),
            _league(code="EPL", name="Duplicate"),
        ],
    )
    with pytest.raises(ValidationError, match="duplicate league codes"):
        load_config(tmp_path)


def test_malformed_season_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=["2023/2024"])
    with pytest.raises(ValidationError, match="YYYY-YYYY"):
        load_config(tmp_path)


def test_non_consecutive_season_years_rejected(tmp_path):
    _write_config_dir(tmp_path, seasons=["2023-2025"])
    with pytest.raises(ValidationError, match="consecutive"):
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


def _league(code: str = "EPL", name: str = "Premier League") -> dict:
    return {
        "code": code,
        "name": name,
        "country": "England",
        "fbref_id": 9,
        "understat_name": "EPL",
        "transfermarkt_code": "GB1",
    }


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


def _write_config_dir(tmp_path, leagues=None, seasons=None, weights=None):
    (tmp_path / "leagues.yaml").write_text(
        yaml.safe_dump({"leagues": leagues or [_league()]})
    )
    (tmp_path / "seasons.yaml").write_text(
        yaml.safe_dump({"seasons": seasons or ["2023-2024"]})
    )
    (tmp_path / "weights.yaml").write_text(
        yaml.safe_dump(weights or _default_weights())
    )

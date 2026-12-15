"""Typed, validated access to the project's YAML configuration.

Every downstream stage (scrapers, xG model, similarity engine, undervalued
finder) reads leagues, seasons, and feature weights through this module
instead of hardcoding them, so scope changes and weight tuning happen in
config/*.yaml, not in code.

Usage:
    from scouting.config import load_config

    config = load_config()
    config.leagues                                   # list[League]
    config.seasons                                    # ["2023-2024", "2024-2025"]
    config.weights.undervalued_score.performance_weight
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, field_validator, model_validator

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
SEASON_PATTERN = re.compile(r"^(\d{4})-(\d{4})$")
WEIGHT_SUM_TOLERANCE = 1e-6


class League(BaseModel):
    code: str
    name: str
    country: str
    fbref_id: int
    understat_name: str
    transfermarkt_code: str


class UndervaluedScoreWeights(BaseModel):
    performance_weight: float
    market_value_weight: float

    @model_validator(mode="after")
    def _sums_to_one(self) -> "UndervaluedScoreWeights":
        total = self.performance_weight + self.market_value_weight
        if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError(f"undervalued_score weights must sum to 1.0, got {total}")
        return self


class SimilarityEngineWeights(BaseModel):
    attacking_output_weight: float
    defensive_output_weight: float
    possession_passing_weight: float
    age_proximity_weight: float

    @model_validator(mode="after")
    def _sums_to_one(self) -> "SimilarityEngineWeights":
        total = (
            self.attacking_output_weight
            + self.defensive_output_weight
            + self.possession_passing_weight
            + self.age_proximity_weight
        )
        if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError(f"similarity_engine weights must sum to 1.0, got {total}")
        return self


class Weights(BaseModel):
    undervalued_score: UndervaluedScoreWeights
    similarity_engine: SimilarityEngineWeights


class Config(BaseModel):
    leagues: list[League]
    seasons: list[str]
    weights: Weights

    @field_validator("leagues")
    @classmethod
    def _unique_league_codes(cls, leagues: list[League]) -> list[League]:
        codes = [league.code for league in leagues]
        if len(codes) != len(set(codes)):
            raise ValueError(f"duplicate league codes in leagues.yaml: {codes}")
        return leagues

    @field_validator("seasons")
    @classmethod
    def _valid_season_format(cls, seasons: list[str]) -> list[str]:
        for season in seasons:
            match = SEASON_PATTERN.match(season)
            if not match:
                raise ValueError(
                    f"season '{season}' must be in 'YYYY-YYYY' format, e.g. '2023-2024'"
                )
            start, end = int(match.group(1)), int(match.group(2))
            if end != start + 1:
                raise ValueError(f"season '{season}' years must be consecutive")
        return seasons

    def league_by_code(self, code: str) -> League:
        for league in self.leagues:
            if league.code == code:
                return league
        raise KeyError(f"no league configured with code '{code}'")

    def season_start_year(self, season: str) -> int:
        return int(SEASON_PATTERN.match(season).group(1))


def load_config(config_dir: Optional[Path] = None) -> Config:
    """Load and validate leagues.yaml, seasons.yaml, and weights.yaml."""
    directory = config_dir or CONFIG_DIR
    leagues_data = _read_yaml(directory / "leagues.yaml")["leagues"]
    seasons_data = _read_yaml(directory / "seasons.yaml")["seasons"]
    weights_data = _read_yaml(directory / "weights.yaml")
    return Config(leagues=leagues_data, seasons=seasons_data, weights=weights_data)


def _read_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)

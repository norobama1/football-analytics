"""Typed, validated access to the project's YAML configuration.

Every downstream stage (loaders, xG model, similarity engine, undervalued
finder) reads leagues, seasons, and feature weights through this module
instead of hardcoding them, so scope changes and weight tuning happen in
config/*.yaml, not in code.

Usage:
    from scouting.config import load_config

    config = load_config()
    config.leagues                          # list[League]
    config.seasons.xg_training              # ["2018-2019", ..., "2021-2022"]
    config.weights.undervalued_score.performance_weight
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
SEASON_PATTERN = re.compile(r"^(\d{4})-(\d{4})$")
WEIGHT_SUM_TOLERANCE = 1e-6


def season_start_year(season: str) -> int:
    """Return the start year of a validated 'YYYY-YYYY' season string."""
    return int(SEASON_PATTERN.match(season).group(1))


class League(BaseModel):
    code: str
    name: str
    country: str
    fbref_id: int
    understat_name: str
    understat_shots_file: str
    fbref_export_name: str
    transfermarkt_code: str


class Seasons(BaseModel):
    xg_training: list[str] = Field(min_length=1)
    xg_validation: list[str] = Field(min_length=1)
    xg_test: list[str] = Field(min_length=1)
    profile_followup: list[str] = Field(min_length=1)
    profile_validation: list[str] = Field(min_length=1)
    profile: list[str] = Field(min_length=1)
    current: list[str] = Field(min_length=1)

    @field_validator("*")
    @classmethod
    def _valid_season_format(cls, seasons: list[str]) -> list[str]:
        for season in seasons:
            match = SEASON_PATTERN.match(season)
            if not match:
                raise ValueError(
                    f"season '{season}' must be in 'YYYY-YYYY' format, e.g. '2023-2024'"
                )
            if int(match.group(2)) != int(match.group(1)) + 1:
                raise ValueError(f"season '{season}' years must be consecutive")
        return seasons

    @model_validator(mode="after")
    def _chronological_xg_splits(self) -> "Seasons":
        training = [season_start_year(s) for s in self.xg_training]
        validation = [season_start_year(s) for s in self.xg_validation]
        test = [season_start_year(s) for s in self.xg_test]
        if not (max(training) < min(validation) and max(validation) < min(test)):
            raise ValueError(
                "xg seasons must be chronological with no overlap: "
                "training, then validation, then test"
            )
        return self

    @model_validator(mode="after")
    def _profile_validation_comes_first(self) -> "Seasons":
        if max(self.profile_validation) >= min(self.profile):
            raise ValueError("profile_validation seasons must come before profile seasons")
        return self

    @model_validator(mode="after")
    def _profiles_outside_xg_training(self) -> "Seasons":
        leaked = sorted(set(self.snapshot) & set(self.xg_training))
        if leaked:
            raise ValueError(f"profile seasons must not be xg_training seasons: {leaked}")
        return self

    @property
    def snapshot(self) -> list[str]:
        """Seasons whose player profiles come from the archived FBref snapshot."""
        return [*self.profile_followup, *self.profile_validation, *self.profile]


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


class Paths(BaseModel):
    understat_dir: Path
    fbref_dir: Path
    fbref_export_file: Path
    transfermarkt_file: Path
    interim_dir: Path

    @field_validator("*")
    @classmethod
    def _relative_to_project_root(cls, path: Path) -> Path:
        return PROJECT_ROOT / path


class Matching(BaseModel):
    fuzzy_threshold: float = Field(ge=0, le=100)


class ColumnSource(BaseModel):
    """Where one feature lives in each FBref file."""

    fbref: str = Field(pattern=r"^[a-z_]+\..+$")
    export: str

    @property
    def fbref_table(self) -> str:
        return self.fbref.split(".", 1)[0]

    @property
    def fbref_column(self) -> str:
        return self.fbref.split(".", 1)[1]


class FeatureGroup(BaseModel):
    minutes: ColumnSource
    counts: dict[str, ColumnSource]
    ratios: dict[str, tuple[str, str]]

    @model_validator(mode="after")
    def _ratios_use_known_counts(self) -> "FeatureGroup":
        for name, parts in self.ratios.items():
            unknown = set(parts) - set(self.counts)
            if unknown:
                raise ValueError(f"ratio '{name}' uses unknown counts: {sorted(unknown)}")
        return self


class Columns(BaseModel):
    outfield: FeatureGroup
    goalkeeper: FeatureGroup


class Club(BaseModel):
    name: str
    aliases: list[str] = []


class Config(BaseModel):
    leagues: list[League]
    seasons: Seasons
    weights: Weights
    paths: Paths
    matching: Matching
    columns: Columns
    clubs: dict[str, list[Club]]
    player_overrides: dict[int, list[str]]

    @field_validator("leagues")
    @classmethod
    def _unique_league_codes(cls, leagues: list[League]) -> list[League]:
        codes = [league.code for league in leagues]
        if len(codes) != len(set(codes)):
            raise ValueError(f"duplicate league codes in leagues.yaml: {codes}")
        return leagues

    @model_validator(mode="after")
    def _unique_club_spellings(self) -> "Config":
        for league, clubs in self.clubs.items():
            spellings = [s for club in clubs for s in (club.name, *club.aliases)]
            repeated = sorted({s for s in spellings if spellings.count(s) > 1})
            if repeated:
                raise ValueError(f"club spellings used twice in {league}: {repeated}")
        return self

    def league_by_code(self, code: str) -> League:
        for league in self.leagues:
            if league.code == code:
                return league
        raise KeyError(f"no league configured with code '{code}'")


def load_config(config_dir: Path | None = None) -> Config:
    """Load and validate every YAML file in the config directory."""
    directory = config_dir or CONFIG_DIR
    pipeline = _read_yaml(directory / "pipeline.yaml")
    return Config(
        leagues=_read_yaml(directory / "leagues.yaml")["leagues"],
        seasons=_read_yaml(directory / "seasons.yaml"),
        weights=_read_yaml(directory / "weights.yaml"),
        paths=pipeline["paths"],
        matching=pipeline["matching"],
        columns=_read_yaml(directory / "columns.yaml"),
        clubs=_read_yaml(directory / "clubs.yaml"),
        player_overrides=_read_yaml(directory / "player_overrides.yaml"),
    )


def _read_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)

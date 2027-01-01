"""Tests for the Transfermarkt loader against a small synthetic database."""

import duckdb
import pandas as pd
import pytest

from scouting.sources.transfermarkt import load_tables


@pytest.fixture
def database(tmp_path, config):
    config.paths.transfermarkt_file = tmp_path / "tm.duckdb"
    with duckdb.connect(str(config.paths.transfermarkt_file)) as connection:
        connection.execute("""
            CREATE TABLE players AS SELECT 1 AS player_id, 'Test Player' AS name,
                '1998-04-02' AS date_of_birth, 'Attack' AS position,
                'Left Winger' AS sub_position, 'unused' AS city_of_birth;
            CREATE TABLE player_valuations AS
                SELECT 1 AS player_id, DATE '2022-06-15' AS date, 5000000 AS market_value_in_eur,
                    11 AS current_club_id, 'GB1' AS player_club_domestic_competition_id
                FROM range(2);
            CREATE TABLE transfers AS SELECT 1 AS player_id, DATE '2023-07-01' AS transfer_date,
                11 AS from_club_id, 12 AS to_club_id, 9000000.0 AS transfer_fee;
            CREATE TABLE clubs AS SELECT 11 AS club_id, 'Test Club' AS name,
                'GB1' AS domestic_competition_id;
        """)
    return config


def test_loads_typed_tables_without_unused_columns(database):
    tables = load_tables(database)
    assert "city_of_birth" not in tables["players"]
    assert tables["players"].loc[0, "date_of_birth"] == pd.Timestamp("1998-04-02")
    assert tables["transfers"].loc[0, "transfer_date"] == pd.Timestamp("2023-07-01")


def test_repeated_valuations_are_dropped(database):
    assert len(load_tables(database)["player_valuations"]) == 1

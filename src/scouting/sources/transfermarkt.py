"""Transfermarkt community dataset: players, dated valuations and transfers.

The data is only read from the local DuckDB file and never scraped. It feeds
the undervalued score and the backtest outcomes, and no model is trained on it.
"""

import duckdb
import pandas as pd

from scouting.config import Config

TABLES = {
    "players": {
        "columns": ["player_id", "name", "date_of_birth", "position", "sub_position"],
        "date": "date_of_birth",
    },
    "player_valuations": {
        "columns": [
            "player_id", "date", "market_value_in_eur", "current_club_id",
            "player_club_domestic_competition_id",
        ],
        "date": "date",
    },
    "transfers": {
        "columns": ["player_id", "transfer_date", "from_club_id", "to_club_id", "transfer_fee"],
        "date": "transfer_date",
    },
    "clubs": {"columns": ["club_id", "name", "domestic_competition_id"], "date": None},
}  # fmt: skip


def load_tables(config: Config) -> dict[str, pd.DataFrame]:
    """Read the needed columns of each table, for all leagues.

    Leagues are not filtered here: a player who leaves for another league is an
    outcome the backtest has to see.
    """
    with duckdb.connect(str(config.paths.transfermarkt_file), read_only=True) as connection:
        return {
            name: _clean(
                connection.sql(f"SELECT {', '.join(spec['columns'])} FROM {name}").df(),
                spec["date"],
            )
            for name, spec in TABLES.items()
        }


def _clean(table: pd.DataFrame, date_column: str | None) -> pd.DataFrame:
    if date_column:
        table[date_column] = pd.to_datetime(table[date_column])
    return table.drop_duplicates(ignore_index=True)

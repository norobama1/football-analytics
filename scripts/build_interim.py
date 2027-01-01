"""Build the cleaned, per-source datasets and the Understat-FBref crosswalk.

Reads data/raw and writes Parquet files to data/interim, then prints the match
rates and every unmatched player.

Usage:
    python scripts/build_interim.py
"""

import pandas as pd

from scouting.config import load_config
from scouting.crosswalk import match_players, match_rates
from scouting.sources import fbref, fbref_export, transfermarkt, understat


def main() -> None:
    config = load_config()
    output = config.paths.interim_dir

    def save(name: str, table: pd.DataFrame) -> None:
        table.to_parquet(output / f"{name}.parquet", index=False)
        print(f"{name}: {len(table):,} rows, {table.shape[1]} columns")

    shots = understat.load_shots(config)
    save("understat_shots", shots)

    profiles = {}
    for name in ("outfield", "goalkeeper"):
        group = getattr(config.columns, name)
        sources = [fbref.load_profiles(config, group), fbref_export.load_profiles(config, group)]
        profiles[name] = pd.concat(sources, ignore_index=True)
        save(f"{name}_profiles", profiles[name])

    seasons = [*config.seasons.snapshot, *config.seasons.current]
    crosswalk = match_players(
        understat.player_seasons(shots, seasons, config),
        pd.concat(profiles.values(), ignore_index=True),
        config,
    )
    save("understat_fbref_crosswalk", crosswalk)

    print("\nUnderstat to FBref match rates")
    print(match_rates(crosswalk).round(4).to_string(index=False))
    print("\nMatches by stage")
    print(crosswalk["method"].value_counts().to_string())
    unmatched = crosswalk.loc[
        crosswalk["method"].isna(),
        ["season", "club", "understat_id", "understat_player", "understat_shots"],
    ]
    print(f"\nUnmatched: {len(unmatched)}")
    if len(unmatched):
        print(unmatched.to_string(index=False))

    print("\nTransfermarkt")
    for name, table in transfermarkt.load_tables(config).items():
        save(f"transfermarkt_{name}", table)


if __name__ == "__main__":
    main()

"""Club crosswalk: map each source's club spelling to one canonical name."""

import pandas as pd

from scouting.config import Config


def canonical_clubs(leagues: pd.Series, spellings: pd.Series, config: Config) -> pd.Series:
    """Return canonical club names, and fail on any spelling not in clubs.yaml."""
    lookup = {
        (league, spelling): club.name
        for league, clubs in config.clubs.items()
        for club in clubs
        for spelling in (club.name, *club.aliases)
    }
    pairs = list(zip(leagues, spellings, strict=True))
    unknown = sorted(set(pairs) - set(lookup))
    if unknown:
        raise ValueError(f"clubs missing from config/clubs.yaml: {unknown}")
    return pd.Series([lookup[pair] for pair in pairs], index=spellings.index, dtype="str")

"""Turn season totals into the shared per-90 schema.

Both FBref sources pass through build_features, so a feature is computed the
same way in the backtest seasons and in the current-season layer.
"""

import pandas as pd

from scouting.config import FeatureGroup

IDENTITY = ["season", "league", "club", "player", "fbref_id", "born", "position", "minutes"]
MINUTES_PER_MATCH = 90


def build_features(totals: pd.DataFrame, group: FeatureGroup) -> pd.DataFrame:
    """Keep identity and totals, and add per-90 rates and ratios.

    Division by zero is turned into a missing value: a player without a single
    take-on has an unknown success rate, not a rate of zero.
    """
    counts = totals[list(group.counts)]
    nineties = (totals["minutes"] / MINUTES_PER_MATCH).where(totals["minutes"] > 0)
    per90 = counts.div(nineties, axis=0).add_suffix("_per90")
    ratios = pd.DataFrame(
        {
            name: totals[numerator] / totals[denominator].where(totals[denominator] > 0)
            for name, (numerator, denominator) in group.ratios.items()
        }
    )
    return pd.concat([totals[IDENTITY], counts, per90, ratios], axis=1).reset_index(drop=True)

"""Player crosswalk from Understat to FBref.

Understat has no birth date, so club and season do the work a birth year does
elsewhere: a name is only ever compared with the same club's squad in the same
season. Stages run from strictest to loosest, and each one only sees the
players that earlier stages left over:

1. override  - a manual entry in config/player_overrides.yaml
2. exact     - equal normalised names
3. tokens    - one name's words contain the other's ("Alisson", "Alisson Becker")
4. fuzzy     - spelling variants above the configured similarity

Stages 2 to 4 accept a pair only if it is unambiguous on both sides.
"""

from collections.abc import Callable

import pandas as pd
from rapidfuzz import fuzz

from scouting.config import Config
from scouting.names import normalise_name

GROUP = ["season", "league", "club"]


def match_players(
    understat: pd.DataFrame, fbref: pd.DataFrame, config: Config
) -> pd.DataFrame:
    """Left-join FBref players onto Understat player-seasons.

    Unmatched rows keep a missing player, method and score, so that they can be
    listed and counted.
    """
    squads = {key: squad for key, squad in fbref.groupby(GROUP)}
    links = []
    for key, rows in understat.groupby(GROUP):
        if key in squads:
            links.extend(_match_squad(rows, squads[key], config))
    linked = pd.DataFrame(links, columns=["understat_row", "fbref_row", "method", "score"])
    linked = linked.set_index("understat_row")
    targets = fbref.loc[linked["fbref_row"], ["player", "fbref_id", "born"]]
    return understat.join(linked[["method", "score"]]).join(targets.set_axis(linked.index))


def match_rates(crosswalk: pd.DataFrame) -> pd.DataFrame:
    """Share of players, and of their shots, matched per season and league."""
    flagged = crosswalk.assign(
        matched=crosswalk["method"].notna(),
        matched_shots=crosswalk["understat_shots"].where(crosswalk["method"].notna(), 0),
    )
    rates = flagged.groupby(["season", "league"]).agg(
        players=("matched", "size"),
        matched=("matched", "sum"),
        shots=("understat_shots", "sum"),
        matched_shots=("matched_shots", "sum"),
    )
    return rates.assign(
        player_rate=rates["matched"] / rates["players"],
        shot_rate=rates["matched_shots"] / rates["shots"],
    ).reset_index()


def _match_squad(
    understat: pd.DataFrame, fbref: pd.DataFrame, config: Config
) -> list[tuple[int, int, str, float]]:
    left = understat["understat_player"].map(normalise_name).to_dict()
    right = fbref["player"].map(normalise_name).to_dict()
    links = []

    def accept(pairs: list[tuple[int, int, float]], method: str) -> None:
        for left_row, right_row, score in pairs:
            links.append((left_row, right_row, method, score))
            del left[left_row], right[right_row]

    overrides = []
    for left_row, understat_id in understat["understat_id"].items():
        wanted = {normalise_name(name) for name in config.player_overrides.get(understat_id, [])}
        overrides.extend((left_row, row, 100.0) for row, name in right.items() if name in wanted)
    accept(overrides, "override")
    accept(_unambiguous(left, right, _exact_score, 100), "exact")
    accept(_unambiguous(left, right, _token_score, 100), "tokens")
    accept(
        _unambiguous(left, right, fuzz.token_sort_ratio, config.matching.fuzzy_threshold), "fuzzy"
    )
    return links


def _exact_score(left: str, right: str) -> float:
    return 100.0 * (left == right)


def _token_score(left: str, right: str) -> float:
    left_words, right_words = set(left.split()), set(right.split())
    return 100.0 * (left_words <= right_words or right_words <= left_words)


def _unambiguous(
    left: dict[int, str],
    right: dict[int, str],
    score: Callable[[str, str], float],
    threshold: float,
) -> list[tuple[int, int, float]]:
    """Pairs at or above the threshold where neither side has a second candidate."""
    pairs = [
        (left_row, right_row, value)
        for left_row, left_name in left.items()
        for right_row, right_name in right.items()
        if (value := score(left_name, right_name)) >= threshold
    ]
    left_rows = [pair[0] for pair in pairs]
    right_rows = [pair[1] for pair in pairs]
    return [
        pair
        for pair in pairs
        if left_rows.count(pair[0]) == 1 and right_rows.count(pair[1]) == 1
    ]

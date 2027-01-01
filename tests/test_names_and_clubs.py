"""Tests for name normalisation and the club crosswalk."""

import pandas as pd
import pytest

from scouting.clubs import canonical_clubs
from scouting.names import normalise_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Martin Ødegaard", "martin odegaard"),
        ("Caglar Söyüncü", "caglar soyuncu"),
        ("Altay Bayındır", "altay bayindir"),
        ("N&#039;Golo Kanté", "ngolo kante"),
        ("Emile Smith-Rowe", "emile smith rowe"),
        ("Jeremiah St. Juste", "jeremiah st juste"),
    ],
)
def test_normalise_name(raw, expected):
    assert normalise_name(raw) == expected


def test_every_source_spelling_maps_to_one_club(config):
    spellings = pd.Series(["Borussia M.Gladbach", "M'Gladbach", "Gladbach"])
    clubs = canonical_clubs(pd.Series(["BL1"] * 3), spellings, config)
    assert clubs.unique().tolist() == ["Borussia Mönchengladbach"]


def test_unknown_club_stops_the_pipeline(config):
    with pytest.raises(ValueError, match="Sunderland"):
        canonical_clubs(pd.Series(["EPL"]), pd.Series(["Sunderland"]), config)

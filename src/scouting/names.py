"""Name normalisation shared by every entity-resolution step."""

import html
import re
import unicodedata

# Letters that Unicode decomposition leaves intact, so removing accents alone
# would keep "Ødegaard" and "Odegaard" apart.
SPECIAL_LETTERS = str.maketrans(
    {"ø": "o", "ł": "l", "đ": "d", "ð": "d", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th"}
)


def normalise_name(name: str) -> str:
    """Return a lowercase, accent-free, punctuation-free form of a name.

    Apostrophes are dropped ("N'Golo" -> "ngolo") and every other separator
    becomes a space ("Smith-Rowe" -> "smith rowe").
    """
    text = html.unescape(name).lower().translate(SPECIAL_LETTERS)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"['’`]", "", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())

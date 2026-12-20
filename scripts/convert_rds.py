"""Convert a worldfootballR_data Understat shot file (.rds) to a UTF-8 CSV.

The archived files are R serialisations, and their text encoding differs from
file to file: pyreadr reads some and fails on others, which rdata reads once
UTF-8 is forced. The CSV is written next to the source file.

Usage:
    python scripts/convert_rds.py data/raw/understat/epl_shot_data.rds
"""

import sys
import warnings
from pathlib import Path

import pandas as pd
import pyreadr
import rdata
from pyreadr.custom_errors import LibrdataError

warnings.filterwarnings("ignore", message="Missing constructor for R class")


def read_rds(path: Path) -> pd.DataFrame:
    try:
        return pyreadr.read_r(str(path))[None]
    except LibrdataError:
        parsed = rdata.parser.parse_file(path)
        return rdata.conversion.convert(
            parsed, default_encoding="utf-8", force_default_encoding=True
        )


def main() -> None:
    source = Path(sys.argv[1])
    frame = read_rds(source)
    target = source.with_suffix(".csv")
    frame.to_csv(target, index=False, encoding="utf-8")
    print(f"wrote {target} {frame.shape}")


if __name__ == "__main__":
    main()

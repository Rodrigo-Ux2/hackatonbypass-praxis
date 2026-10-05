"""Access to the kit CSV files (Spanish file names and headers) exposing English names to the code."""
import csv
from collections.abc import Iterator
from pathlib import Path

import pandas as pd

from adapters.names import COLUMNS, KIT_FILES

LEGACY_COLUMNS = {english: legacy for legacy, english in COLUMNS.items()}


def legacy_column(name: str) -> str:
    """English column name -> name used by the kit (views and CSV headers)."""
    return LEGACY_COLUMNS.get(name, name)


def kit_path(root: Path | str, name: str) -> Path:
    return Path(root) / f'{KIT_FILES.get(name, name)}.csv'


def english_names(columns) -> list[str]:
    return [COLUMNS.get(c, c) for c in columns]


def read_rows(root: Path | str, name: str) -> Iterator[dict[str, str]]:
    """Rows of a kit table as dicts keyed by the English column names."""
    with kit_path(root, name).open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            yield {COLUMNS.get(k, k): v for k, v in row.items()}


def read_csv(path: Path | str, **kwargs) -> pd.DataFrame:
    """pandas.read_csv with English column names; `usecols` is given in English as well."""
    usecols = kwargs.pop('usecols', None)
    if usecols is not None and not callable(usecols):
        kwargs['usecols'] = [legacy_column(c) for c in usecols]
    frame = pd.read_csv(path, **kwargs)
    return frame.rename(columns=lambda c: COLUMNS.get(c, c))


def read_table(root: Path | str, name: str, **kwargs) -> pd.DataFrame:
    return read_csv(kit_path(root, name), **kwargs)

"""Convert reviewed data and numbered destinations into a deterministic layout."""

import csv
import re
from pathlib import Path

from .layout import Field, Layout, NextRow, Skip


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        names = [v.strip() for v in next(reader, [])]
        if not names or not all(names) or len(names) != len(set(names)):
            raise ValueError("Use a CSV with distinct, nonempty column names.")
        if len(names) > 128:
            raise ValueError("Split the CSV into at most 128 columns.")
        rows = []
        for fields in reader:
            if not fields:
                continue
            if len(fields) != len(names):
                raise ValueError(f"Column count changed at line {reader.line_num}.")
            if len(rows) >= 1000 or (len(rows) + 1) * len(names) > 30000:
                raise ValueError(
                    "Split the file into smaller batches (1,000 rows or 30,000 cells)."
                )
            rows.append(dict(zip(names, fields)))
        if not rows:
            raise ValueError("Add at least one record below the header.")
        return rows


def make_layout(positions, excel):
    if any(type(n) is not int or not 0 <= n <= 128 for n in positions.values()):
        raise ValueError("Use whole positions from 0 to 128.")
    selected = sorted((i, name) for name, i in positions.items() if i)
    if not selected:
        raise ValueError("Map at least one field.")
    steps = []
    current = 1
    for i, name in selected:
        if i < current:
            raise ValueError(
                f"Two fields use position {i}. Choose another position or 0 to omit."
            )
        if i > current:
            steps.append(Skip(i - current))
        steps.append(Field(name, tab=i != selected[-1][0]))
        current = i + 1
    return Layout(*steps, end=NextRow() if excel else None)


def validate_rows(rows, positions, excel):
    layout = make_layout(positions, excel)
    for i, row in enumerate(rows, 1):
        for name, pos in positions.items():
            if not pos:
                continue
            text = row[name].lstrip()
            if (
                excel
                and text.startswith(("=", "+", "-", "@"))
                and not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text)
            ):
                raise ValueError(
                    f"Row {i}, {name} could be a formula. Review it or prefix with an apostrophe."
                )
        layout.prepare(row)
    return layout

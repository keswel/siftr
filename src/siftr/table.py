"""Declare an editable lookup table without coupling it to an editor."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True)
class Table:
    name: str
    columns: Sequence[str]
    key: str
    choices: Mapping[str, Sequence[str]] = field(default_factory=dict)

    def __post_init__(self):
        if not self.name.strip() or isinstance(self.columns, str):
            raise ValueError("Provide a table name and a sequence of column names")
        columns = tuple(self.columns)
        if any(not c.strip() for c in columns) or len(set(columns)) != len(columns):
            raise ValueError("Column names must be nonempty and unique")
        if self.key not in columns:
            raise ValueError(f"Unknown key column: {self.key}")
        options = {}
        for column, values in self.choices.items():
            if column not in columns:
                raise ValueError(f"Unknown choice column: {column}")
            if isinstance(values, str) or not values:
                raise ValueError(f"Expected a sequence of choices for {column}")
            options[column] = tuple(values)
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "choices", MappingProxyType(options))

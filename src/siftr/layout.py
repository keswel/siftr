from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from time import sleep
from typing import Protocol


class RecordError(ValueError):
    """A row cannot be rendered safely."""


class Keyboard(Protocol):
    def type(self, text: str) -> None: ...
    def press(self, key: str) -> None: ...
    def release(self, key: str) -> None: ...


@dataclass(frozen=True)
class Field:
    """Read a mapping key or attribute. A formatter receives (value, record)."""

    name: str
    fmt: Callable[[object, object], object] | None = None
    tab: bool = True

    def render(self, record: object) -> str:
        try:
            value = (
                record[self.name]
                if isinstance(record, Mapping)
                else getattr(record, self.name)
            )
        except (KeyError, AttributeError) as exc:
            raise RecordError(f"Missing field {self.name!r}") from exc
        if self.fmt is not None:
            value = self.fmt(value, record)
        text = "" if value is None else str(value)
        if any(ord(c) < 32 or ord(c) == 127 for c in text):
            raise RecordError(f"Control character in field {self.name!r}")
        return text


@dataclass(frozen=True)
class Skip:
    """Move right by count cells."""

    count: int

    def __post_init__(self):
        if type(self.count) is not int or self.count < 1:
            raise ValueError("count must be a positive integer")


@dataclass(frozen=True)
class NextRow:
    """Press Enter, then Shift+Tab back times."""

    back: int = 0

    def __post_init__(self):
        if type(self.back) is not int or self.back < 0:
            raise ValueError("back must be a nonnegative integer")


def _tap(keyboard: Keyboard, key: str) -> None:
    keyboard.press(key)
    keyboard.release(key)


class Layout:
    def __init__(self, *columns: Field | Skip, end: NextRow | None = NextRow()):
        if not any(isinstance(c, Field) for c in columns):
            raise ValueError("A layout needs at least one field")
        if not all(isinstance(c, (Field, Skip)) for c in columns):
            raise TypeError("Expected Field or Skip")
        if end is not None and not isinstance(end, NextRow):
            raise TypeError("Expected NextRow or None")
        self.columns = columns
        self.end = end

    def prepare(self, record: object):
        """Render one complete row without emitting any input."""
        return tuple(self._plan(record))

    def _plan(self, record: object):
        for column in self.columns:
            if isinstance(column, Skip):
                for _ in range(column.count):
                    yield "tab", ""
            else:
                yield "text", column.render(record)
                if column.tab:
                    yield "tab", ""
        if self.end is not None:
            yield "enter", ""
            for _ in range(self.end.back):
                yield "back", ""

    def write(
        self,
        records: Iterable[object],
        keyboard: Keyboard,
        *,
        delay: float = 0.05,
        release_modifiers: bool = False,
    ) -> None:
        """Render the entire batch before sending input. Delay is in seconds."""
        actions = [action for row in records for action in self.prepare(row)]
        self.play(actions, keyboard, delay=delay, release_modifiers=release_modifiers)

    @staticmethod
    def play(actions, keyboard: Keyboard, *, delay: float, release_modifiers: bool):
        if not 0 <= delay < float("inf"):
            raise ValueError("delay must be finite and nonnegative")
        if actions and release_modifiers:
            for modifier in ("alt", "ctrl", "shift"):
                for suffix in ("", "_l", "_r"):
                    keyboard.release(modifier + suffix)
            sleep(delay)
        for key, text in actions:
            if key == "text":
                keyboard.type(text)
            elif key == "back":
                keyboard.press("shift")
                try:
                    _tap(keyboard, "tab")
                finally:
                    keyboard.release("shift")
            else:
                _tap(keyboard, key)
            if delay:
                sleep(delay)

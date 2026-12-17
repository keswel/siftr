"""Review a list of identifiers before fetching any records."""

from collections.abc import Callable, Iterable, Sequence
from itertools import pairwise
from typing import Literal

Check = Callable[[Sequence[str]], dict[int, str]]
Choice = Literal["y", "n", "c"]


def repeated(ids: Sequence[str]) -> dict[int, str]:
    """Treat decimal IDs with different zero padding as the same ID."""
    seen = set()
    flagged = {}
    for index, value in enumerate(ids):
        key = int(value) if value.isdecimal() else value
        if key in seen:
            flagged[index] = "It's already in this list."
        seen.add(key)
    return flagged


def outside_sequence(ids: Sequence[str], label: str = "ID") -> dict[int, str]:
    """Flag numeric IDs outside the longest run. Ties favor the highest run."""
    if not ids:
        return {}
    values = [int(value) for value in ids]
    numbers = sorted(set(values))
    start = lo = hi = numbers[0]
    for prev, current in pairwise(numbers):
        if current != prev + 1:
            start = current
        if current - start >= hi - lo:
            lo, hi = start, current
    others = str(lo) if lo == hi else f"{lo} to {hi}"
    return {
        i: f"It doesn't follow the other {label}s ({others})."
        for i, value in enumerate(values)
        if not lo <= value <= hi
    }


def flag(ids: Sequence[str], checks: Iterable[Check]) -> dict[int, str]:
    """Keep the first reason for each flagged position."""
    reasons = {}
    for check in checks:
        for index, reason in check(ids).items():
            reasons.setdefault(index, reason)
    return reasons


def review(
    ids: Sequence[str],
    checks: Iterable[Check],
    ask: Callable[[str, str], Choice],
) -> list[tuple[str, bool]] | None:
    """Return accepted IDs and their warning flags, or None to cancel the batch."""
    reasons = flag(ids, checks)
    kept = []
    for index, value in enumerate(ids):
        if index in reasons:
            choice = ask(value, reasons[index])
            if choice == "c":
                return None
            if choice == "n":
                continue
            if choice != "y":
                raise ValueError("Expected y, n, or c")
        kept.append((value, index in reasons))
    return kept

from abc import ABC, abstractmethod
from collections.abc import Iterable

from .layout import Keyboard, Layout


class Plugin(ABC):
    """Supply records and their destination layout."""

    layout: Layout

    @abstractmethod
    def records(self) -> Iterable[object]:
        """Yield records in spreadsheet order."""

    def write(self, keyboard: Keyboard, *, delay: float = 0.05) -> None:
        self.layout.write(self.records(), keyboard, delay=delay)

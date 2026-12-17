from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import partial

from .checks import Check, Choice, review
from .layout import Keyboard, Layout
from .queue import PasteQueue
from .table import Table
from .ui import UI


class SessionExpired(Exception):
    """Raise from fetch when the request needs a new session."""


class Plugin:
    """Implement records for a stream or fetch for an ID-based data source."""

    name = ""
    id_label = "ID"
    checks: Sequence[Check] = ()
    tables: Sequence[Table] = ()
    paste_target: str | None = None
    layout: Layout

    def records(self) -> Iterable[object]:
        """Yield records in spreadsheet order."""
        raise NotImplementedError("Implement records() to use write()")

    def login(self, ui: UI) -> object:
        """Return the session for this batch. No credentials are needed by default."""
        return None

    def fetch(self, record_id: str, session: object) -> object:
        """Return one record for an accepted ID, or None to skip it."""
        raise NotImplementedError("Implement fetch() to use BatchRunner")

    def renew(self, ui: UI, session: object) -> object:
        """Return a replacement session or None to stop the batch."""
        return self.login(ui)

    def confirm_duplicate(self, ui: UI, value: str, reason: str) -> Choice:
        return ui.confirm(f"{self.id_label} {value}: {reason} Add it anyway?")

    def review(self, ids: Sequence[str], ui: UI) -> list[tuple[str, bool]] | None:
        """Review IDs before fetching. Cancellation returns None."""
        return review(ids, self.checks, partial(self.confirm_duplicate, ui))

    def prepare_record(self, record: object, flagged: bool, ui: UI) -> object:
        """Enrich the record, or return None to omit it from the queue."""
        return record

    def progress(self, ui: UI, record_id: str, current: int, total: int) -> None:
        if total > 1:
            ui.report(f"{self.id_label} {record_id} ({current} of {total})")

    def skipped(self, ui: UI, remaining_ids: Sequence[str], *, renewed: bool) -> None:
        reason = "Retry failed." if renewed else "Session not renewed."
        ui.report(f"{reason} Skipped {self.id_label}s: {', '.join(remaining_ids)}")

    def write(self, keyboard: Keyboard, *, delay: float = 0.05) -> None:
        self.layout.write(self.records(), keyboard, delay=delay)


@dataclass(repr=False)
class BatchRunner:
    """Keep the current session across batches and retry each expired fetch once."""

    plugin: Plugin
    ui: UI
    session: object
    queue: PasteQueue

    def run(self, accepted: Sequence[tuple[str, bool]]) -> int:
        """Enqueue reviewed records in order and return the number added."""
        completed = 0
        total = len(accepted)
        try:
            for index, (value, flagged) in enumerate(accepted):
                self.queue.set_progress((index + 1, total))
                self.plugin.progress(self.ui, value, index + 1, total)
                try:
                    record = self.plugin.fetch(value, self.session)
                except SessionExpired:
                    replacement = self.plugin.renew(self.ui, self.session)
                    if replacement is None:
                        self.plugin.skipped(
                            self.ui, [v for v, _ in accepted[index:]], renewed=False
                        )
                        break
                    self.session = replacement
                    try:
                        record = self.plugin.fetch(value, self.session)
                    except SessionExpired:
                        self.plugin.skipped(
                            self.ui, [v for v, _ in accepted[index:]], renewed=True
                        )
                        break
                if record is None:
                    continue
                row = self.plugin.prepare_record(record, flagged, self.ui)
                if row is not None:
                    self.queue.enqueue(row)
                    completed += 1
        finally:
            self.queue.set_progress(None)
        return completed

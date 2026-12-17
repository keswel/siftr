"""A single consumer for rows collected by a plugin."""

from contextlib import nullcontext
from threading import Lock

from .layout import Layout

HOTKEYS = "Left Ctrl + Left Shift: paste\nLeft Ctrl + Left Alt + Backspace: clear"


def _count(n):
    return f"{n} row{'' if n == 1 else 's'}"


def summary(rows):
    return f"{_count(len(rows))} ready.", (), HOTKEYS


class QueueMessages:
    """Override to localize progress or show a record identifier."""

    def loading(self, current, total):
        return f"Loading row {current} of {total}..."

    def typing(self, current, total, record):
        return f"Pasting row {current} of {total}..."

    def done(self, count):
        return f"Pasted {_count(count)}."

    def empty(self):
        return "Awaiting data..."


class PasteQueue:
    """Take one snapshot per paste. Rows added during playback stay queued."""

    def __init__(
        self,
        layout: Layout,
        *,
        preview=summary,
        report=print,
        messages=None,
        on_pasted=None,
    ):
        self.layout = layout
        self.on_pasted = on_pasted
        self.preview = preview
        self.messages = messages or QueueMessages()
        self.report = report
        self.overlay = None
        self._rows = []
        self._lock = Lock()
        self._progress = None
        self._busy = False

    def enqueue(self, row):
        with self._lock:
            self._rows.append(row)

    def __len__(self):
        with self._lock:
            return len(self._rows)

    def snapshot(self):
        with self._lock:
            return tuple(self._rows)

    @property
    def ready(self):
        with self._lock:
            return bool(self._rows) and not self._busy and not self._progress

    def set_progress(self, progress):
        with self._lock:
            self._progress = progress
        if self.overlay and self.overlay.visible:
            self.overlay.update_text(*self.content())

    def content(self):
        with self._lock:
            if self._busy:
                return "Pasting...", (), ""
            if self._progress:
                current, total = self._progress
                return self.messages.loading(current, total), (), ""
            rows = tuple(self._rows)
        return self.preview(rows) if rows else (self.messages.empty(), (), "")

    def clear(self):
        with self._lock:
            if self._busy or self._progress:
                return
            n = len(self._rows)
            self._rows.clear()
        message = (
            f"Removed {_count(n)}. Nothing was pasted." if n else "Nothing to remove."
        )
        if n:
            self.report(message)
        if self.overlay:
            self.overlay.update_text(message)

    def paste(self, keyboard, *, block=nullcontext, delay=0.05):
        """Return the completed row count. On failure leave uncompleted rows queued."""
        with self._lock:
            if self._busy or self._progress or not self._rows:
                return 0
            batch = tuple(self._rows if self.layout.end is not None else self._rows[:1])
            self._busy = True
        completed = 0
        try:
            plans = [self.layout.prepare(row) for row in batch]
            if self.overlay:
                self.overlay.update_text(f"Pasting {_count(len(batch))}...")
            with block():
                for plan in plans:
                    if self.overlay:
                        self.overlay.update_text(
                            self.messages.typing(
                                completed + 1, len(batch), batch[completed]
                            )
                        )
                    self.layout.play(
                        plan, keyboard, delay=delay, release_modifiers=completed == 0
                    )
                    completed += 1
                    if self.on_pasted is not None:
                        self.on_pasted(batch[completed - 1])
            if self.overlay:
                self.overlay.update_text(self.messages.done(completed))
            return completed
        finally:
            with self._lock:
                del self._rows[:completed]
                self._busy = False

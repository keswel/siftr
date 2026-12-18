"""Bind a paste queue to Windows hotkeys for the lifetime of a context."""

import ctypes
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from threading import Lock

from .desktop import DesktopKeyboard, KeyboardInputError
from .layout import RecordError


class TargetChanged(RuntimeError):
    """The destination is missing or lost focus."""


class PasteCancelled(RuntimeError):
    """The operator pressed Escape during playback."""


def foreground():
    """Return the active window handle, class and caption on Windows."""
    from ctypes import wintypes

    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    handle = user.GetForegroundWindow()
    if not handle:
        raise TargetChanged("No foreground window")
    name = ctypes.create_unicode_buffer(256)
    title = ctypes.create_unicode_buffer(2048)
    user.GetClassNameW(wintypes.HWND(handle), name, len(name))
    user.GetWindowTextW(wintypes.HWND(handle), title, len(title))
    return handle, name.value, title.value


class WindowTarget:
    """Pin a paste to the window that matched the title and optional class."""

    def __init__(self, title: str, window_class: str | None = None):
        if not title.strip():
            raise ValueError("A nonempty window title is required")
        self.title = title
        self.window_class = window_class

    def bind(self):
        def match():
            handle, name, caption = foreground()
            if (
                self.window_class and self.window_class != name
            ) or self.title.casefold() not in caption.casefold():
                raise TargetChanged(
                    f"Select the target window containing {self.title!r}."
                )
            return handle

        initial = match()

        def verify():
            if match() != initial:
                raise TargetChanged("The foreground window changed.")

        return verify


class Hotkeys:
    """Process key transitions serially, outside the system hook callback."""

    def __init__(self, queue, paste):
        self.queue = queue
        self.paste = paste
        self.held = set()

    def handle(self, key, down):
        overlay = self.queue.overlay
        if not down:
            self.held.discard(key)
            if key == "ctrl_l" and overlay:
                overlay.hide()
            return
        if key in self.held:
            return
        self.held.add(key)
        if key == "ctrl_l" and overlay:
            overlay.show(*self.queue.content())
        if {"ctrl_l", "shift_l"} <= self.held:
            self.paste()


@contextmanager
def listen(queue, *, target=None, colors=None, delay=0.05, show_overlay=True):
    """Activate the desktop controls until the context exits."""
    if not 0 <= delay < float("inf"):
        raise ValueError("delay must be finite and nonnegative")
    if sys.platform != "win32":
        raise OSError("Desktop hotkeys require Windows")
    from . import keyboard_hook

    DesktopKeyboard.require_backend()

    def paste():
        if not queue.ready:
            return
        try:
            check = target.bind() if target else None

            def verify():
                if keyboard_hook.cancelled():
                    raise PasteCancelled("Escape pressed.")
                if check:
                    check()

            keyboard = DesktopKeyboard(verify=verify)
            queue.paste(keyboard, block=keyboard_hook.input_blocked, delay=delay)
        except (TargetChanged, KeyboardInputError, RecordError, PasteCancelled) as exc:
            message = f"Paste stopped: {exc} Check the current row before retrying."
            queue.report(message)
            if queue.overlay:
                queue.overlay.update_text(message)

    hotkeys = Hotkeys(queue, paste)
    gate = Lock()
    stopping = False

    def report_failure(future):
        if not future.cancelled() and (exc := future.exception()) is not None:
            logging.getLogger(__name__).error("Hotkey callback failed", exc_info=exc)

    def submit(callback, *args):
        with gate:
            if stopping:
                return
            future = worker.submit(callback, *args)
        future.add_done_callback(report_failure)

    def attach(view):
        queue.overlay = view

    def stop_worker():
        nonlocal stopping
        with gate:
            stopping = True
        worker.shutdown(wait=True, cancel_futures=True)

    with ExitStack() as stack:
        if show_overlay:
            from . import overlay

            service = overlay.start(attach, colors=colors)
            stack.callback(attach, None)
            stack.callback(service.stop)
        worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="siftr-input")
        hook = keyboard_hook.start(
            lambda: submit(queue.clear),
            on_press=lambda key: submit(hotkeys.handle, key, True),
            on_release=lambda key: submit(hotkeys.handle, key, False),
        )
        stack.callback(hook.stop)
        stack.callback(stop_worker)
        yield

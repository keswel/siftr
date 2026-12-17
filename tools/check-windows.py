"""Run on an unlocked Windows desktop. Keep the same window focused during this check."""

import ctypes
import gc
import sys
from pathlib import Path
from queue import Queue
from time import monotonic, sleep
from unittest.mock import patch


def check_overlay(overlay):
    foreground = ctypes.windll.user32.GetForegroundWindow
    foreground.restype = ctypes.c_void_p
    initial = foreground()
    if not initial:
        raise RuntimeError("Focus a desktop window before running this check")

    states = Queue()

    class Probe(overlay._Window):
        def show(self, *args):
            super().show(*args)
            self.window.update_idletasks()
            states.put((self.label.cget("text"), self.window.winfo_viewable()))

        def _render(self, *args):
            super()._render(*args)
            if self.window.winfo_viewable():
                states.put((self.label.cget("text"), True))

        def hide(self):
            super().hide()
            states.put(("Hidden", self.window.winfo_viewable()))

    def verify(state):
        observed = states.get(timeout=3)
        if observed != state:
            raise AssertionError(f"Expected {state}, saw {observed}")
        # Activation can arrive after the first frame maps.
        deadline = monotonic() + 0.1
        while monotonic() < deadline:
            if foreground() != initial:
                raise AssertionError(f"Foreground changed during {state}")
            sleep(0.005)

    with patch.object(overlay, "_Window", Probe):
        service = overlay.start(lambda _: None)
        try:
            view = service.ready.result(timeout=5)
            view.show("Preview", [(["Item", "Quantity"], "muted")], "Focus check")
            verify(("Preview", True))
            view.update_text("Updated")
            verify(("Updated", True))
            view.hide()
            verify(("Hidden", False))
        finally:
            service.stop()
        if service._thread.is_alive() or foreground() != initial:
            raise AssertionError("Overlay failed to exit cleanly")
    gc.collect()


def check_hook(hook):
    def pass_through(*_):
        # Forward directly to Windows without reading, blocking or injecting keys.
        return hook._LowLevelKeyboardProc(
            lambda code, w, l: hook._user32.CallNextHookEx(None, code, w, l)
        )

    with patch.object(hook, "_make_proc", pass_through):
        service = hook.start(lambda: None)
        service.stop()
        if service._thread.is_alive():
            raise AssertionError("Hook thread is still running")


def main():
    if sys.platform != "win32":
        raise SystemExit("This check requires Windows.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from siftr import keyboard_hook, overlay

    for _ in range(2):
        check_overlay(overlay)
    print("Overlay show, update, hide and shutdown preserved focus.")
    check_hook(keyboard_hook)
    print("Pass-through hook started and stopped.")


if __name__ == "__main__":
    main()

import ctypes
import threading
import tkinter as tk
from concurrent.futures import Future, wait
from ctypes import wintypes
from queue import Empty, SimpleQueue

COLORS = {
    "muted": "#a1a1aa",
    "warning": "#fcd34d",
    "overlay_bg": "#18181b",
    "overlay_text": "#fafafa",
    "overlay_border": "#52525b",
    "success": "#86efac",
    "accent": "#7dd3fc",
}

_BORDER_PX = 1  # the window's overlay_border color shows through this gap


def _initialize_root(root):
    # Tk can activate its hidden root on Windows during its first idle cycle.
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    initial = user.GetForegroundWindow()
    root.update_idletasks()
    if initial and user.GetForegroundWindow() == int(root.wm_frame(), 16):
        user.SetForegroundWindow(initial)


def _get_cursor_pos():
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


class _Window:
    """Tk widgets stay on the UI thread."""

    def __init__(self, root, *, colors=None):
        self.root = root
        _initialize_root(root)
        self.colors = {**COLORS, **(colors or {})}
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-disabled", True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 0.95)
        self.window.config(bg=self.colors["overlay_border"])
        self.body = tk.Frame(self.window, bg=self.colors["overlay_bg"], padx=12, pady=8)
        self.body.pack(padx=_BORDER_PX, pady=_BORDER_PX)
        self.label = tk.Label(
            self.body,
            text="",
            bg=self.colors["overlay_bg"],
            fg=self.colors["overlay_text"],
            font=("Segoe UI", 10, "bold"),
            justify=tk.LEFT,
        )
        self.label.pack(anchor="w")
        self.footer = tk.Label(
            self.body,
            text="",
            bg=self.colors["overlay_bg"],
            fg=self.colors["muted"],
            font=("Segoe UI", 9),
            justify=tk.LEFT,
        )
        self.table = None
        self._content = None

    def _move_to_cursor(self):
        x, y = _get_cursor_pos()
        self.window.geometry(f"+{x + 10}+{y - 30}")

    def _render(self, text, rows, footer):
        if (text, rows, footer) == self._content:
            return
        self._content = (text, rows, footer)
        self.label.config(text=text)
        self.footer.pack_forget()
        if self.table:
            self.table.destroy()
            self.table = None
        if rows:
            self.table = tk.Frame(self.body, bg=self.colors["overlay_bg"])
            self.table.pack(anchor="w", pady=(6, 0))
            for r, (cells, color) in enumerate(rows):
                for c, cell in enumerate(cells):
                    tk.Label(
                        self.table,
                        text=cell,
                        bg=self.colors["overlay_bg"],
                        fg=self.colors[color],
                        font=("Segoe UI", 10),
                    ).grid(row=r, column=c, sticky="w", padx=(0, 14))
        if footer:
            self.footer.config(text=footer)
            self.footer.pack(anchor="w", pady=(8, 0))

    def show(self, text, rows, footer):
        self._render(text, rows, footer)
        self._move_to_cursor()
        # Create the disabled native window while withdrawn, before the first show.
        self.window.update_idletasks()
        self.window.deiconify()

    def hide(self):
        self.window.withdraw()

    def drain(self, commands):
        self.root.after(16, self.drain, commands)
        while True:
            try:
                op, args = commands.get_nowait()
            except Empty:
                return
            if op == "stop":
                self.root.destroy()
                return
            if op == "show":
                self.show(*args)
            elif op == "hide":
                self.hide()
            else:
                self._render(*args)


class Overlay:
    """Queue updates without calling Tk from keyboard threads."""

    def __init__(self, root, *, colors=None):
        window = _Window(root, colors=colors)
        self._commands = SimpleQueue()
        self.visible = False

        root.after(0, window.drain, self._commands)

    def show(self, text="Ready", rows=(), footer=""):
        self.visible = True
        self._commands.put(("show", (text, rows, footer)))

    def update_text(self, text, rows=(), footer=""):
        self._commands.put(("update", (text, rows, footer)))

    def hide(self):
        self.visible = False
        self._commands.put(("hide", ()))

    def close(self):
        self._commands.put(("stop", ()))


STARTUP_WAIT_S = 3


class OverlayService:
    def __init__(self, on_ready, colors):
        self.ready = Future()
        self._thread = threading.Thread(
            target=self._run, args=(on_ready, colors), daemon=True
        )
        self._thread.start()
        if wait([self.ready], timeout=STARTUP_WAIT_S).done:
            self.ready.result()

    def _run(self, on_ready, colors):
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            view = Overlay(root) if colors is None else Overlay(root, colors=colors)
            on_ready(view)
        except (tk.TclError, OSError, RuntimeError, ValueError) as exc:
            self.ready.set_exception(exc.with_traceback(None))
            return
        else:
            self.ready.set_result(view)
        finally:
            if not self.ready.done():
                self.ready.set_exception(RuntimeError("Overlay initialization failed"))
            if self.ready.exception() is not None and root is not None:
                root.destroy()
        root.mainloop()

    def stop(self):
        if self._thread.is_alive():
            self.ready.result().close()
            self._thread.join()


def start(on_ready, *, colors=None):
    """Attach the overlay once ready, even when startup exceeds STARTUP_WAIT_S."""
    return OverlayService(on_ready, colors)

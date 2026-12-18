import contextlib
import ctypes
import threading
from concurrent.futures import Future
from ctypes import wintypes

_WH_KEYBOARD_LL = 13
_HC_ACTION = 0
_LLKHF_INJECTED = 0x10
_SWALLOW = 1  # any non-zero return stops the key reaching other apps


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


_LowLevelKeyboardProc = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.SetWindowsHookExW.argtypes = [
    ctypes.c_int,
    _LowLevelKeyboardProc,
    wintypes.HINSTANCE,
    wintypes.DWORD,
]
_user32.SetWindowsHookExW.restype = wintypes.HHOOK
_user32.CallNextHookEx.argtypes = [
    wintypes.HHOOK,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_user32.CallNextHookEx.restype = ctypes.c_ssize_t
_user32.GetMessageW.argtypes = [
    ctypes.c_void_p,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
]
_user32.GetMessageW.restype = ctypes.c_int
_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE

_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short

_VK_BACK = 0x08
_VK_ESCAPE = 0x1B
_VK_LCONTROL = 0xA2
# Left Alt only: Right Alt is AltGr on many layouts, which Windows reports as Ctrl + Alt.
_VK_LMENU = 0xA4
_KEY_DOWN_MSGS = (0x0100, 0x0104)  # WM_KEYDOWN, WM_SYSKEYDOWN (Alt held)

_input_block_active = threading.Event()
_cancelled = threading.Event()
_block_lock = threading.Lock()
_block_depth = 0

_user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
_user32.UnhookWindowsHookEx.restype = wintypes.BOOL
_user32.PostThreadMessageW.argtypes = [
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_user32.PostThreadMessageW.restype = wintypes.BOOL


@contextlib.contextmanager
def input_blocked():
    global _block_depth
    with _block_lock:
        if not _block_depth:
            _cancelled.clear()
        _block_depth += 1
        _input_block_active.set()
    try:
        yield
    finally:
        with _block_lock:
            _block_depth -= 1
            if not _block_depth:
                _input_block_active.clear()


def cancelled():
    return _cancelled.is_set()


def _held(vk):
    return _user32.GetAsyncKeyState(vk) & 0x8000


_VK_UNASSIGNED = 0xE8
_KEYEVENTF_KEYUP = 0x2


def _mask_alt():
    """
    Tap a key no app uses, so letting go of Alt after the hotkey doesn't count as a
    lone Alt press (which would show Excel's ribbon key hints). Same trick AutoHotkey uses.
    """
    _user32.keybd_event(_VK_UNASSIGNED, 0, 0, 0)
    _user32.keybd_event(_VK_UNASSIGNED, 0, _KEYEVENTF_KEYUP, 0)


_MODIFIERS = {_VK_LCONTROL: "ctrl_l", 0xA0: "shift_l"}


def _make_proc(on_clear, on_press=None, on_release=None):

    swallowing_backspace = False
    swallowing_escape = False

    def _on_clear_hotkey():
        _mask_alt()
        on_clear()

    def _proc(nCode, wParam, lParam):
        nonlocal swallowing_backspace, swallowing_escape
        if nCode == _HC_ACTION:
            kb = ctypes.cast(lParam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
            if not (kb.flags & _LLKHF_INJECTED):
                blocked = _input_block_active.is_set()
                if kb.vkCode == _VK_ESCAPE and (blocked or swallowing_escape):
                    swallowing_escape = wParam in _KEY_DOWN_MSGS
                    if swallowing_escape and blocked:
                        _cancelled.set()
                    return _SWALLOW
                key = _MODIFIERS.get(kb.vkCode)
                if key:
                    if wParam in _KEY_DOWN_MSGS:
                        if not blocked and on_press:
                            on_press(key)
                    elif on_release:
                        on_release(key)
                if (
                    kb.vkCode == _VK_BACK
                    and wParam not in _KEY_DOWN_MSGS
                    and swallowing_backspace
                ):
                    swallowing_backspace = False
                    return _SWALLOW
                if blocked:
                    return _SWALLOW
                if (
                    kb.vkCode == _VK_BACK
                    and wParam in _KEY_DOWN_MSGS
                    and (
                        swallowing_backspace
                        or (_held(_VK_LCONTROL) and _held(_VK_LMENU))
                    )
                ):
                    if not swallowing_backspace:
                        swallowing_backspace = True
                        _on_clear_hotkey()
                    return _SWALLOW
        return _user32.CallNextHookEx(None, nCode, wParam, lParam)

    return _LowLevelKeyboardProc(_proc)


class KeyboardHook:
    """Own the callback and its Windows message loop on one thread."""

    def __init__(self, on_clear, on_press, on_release):
        self.ready = Future()
        self._thread = threading.Thread(
            target=self._run, args=(on_clear, on_press, on_release), daemon=True
        )
        self._thread.start()
        self.ready.result()

    def _run(self, on_clear, on_press, on_release):
        try:
            msg = wintypes.MSG()
            # Create the thread's message queue before stop can post WM_QUIT.
            _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            proc = _make_proc(on_clear, on_press, on_release)
            handle = _user32.SetWindowsHookExW(
                _WH_KEYBOARD_LL, proc, _kernel32.GetModuleHandleW(None), 0
            )
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
        except (ctypes.ArgumentError, OSError, RuntimeError, ValueError) as exc:
            self.ready.set_exception(exc)
            return
        else:
            self.ready.set_result(None)
        finally:
            if not self.ready.done():
                self.ready.set_exception(
                    RuntimeError("Keyboard hook initialization failed")
                )

        try:
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            _user32.UnhookWindowsHookEx(handle)

    def stop(self):
        if self._thread.is_alive():
            if (
                not _user32.PostThreadMessageW(self._thread.native_id, 0x0012, 0, 0)
                and self._thread.is_alive()
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            self._thread.join()


def start(on_clear, *, on_press=None, on_release=None):
    """Listen for clear and left modifier events. Callbacks must return promptly."""
    return KeyboardHook(on_clear, on_press, on_release)

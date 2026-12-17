import ctypes
import sys
import threading
import unittest
from unittest.mock import Mock, patch

if sys.platform == "win32":
    from siftr import keyboard_hook as hook
    from siftr import overlay


@unittest.skipUnless(sys.platform == "win32", "Windows message loop")
class HookTests(unittest.TestCase):
    def setUp(self):
        self.win = Mock()
        self.win.CallNextHookEx.return_value = 0
        api = patch.object(hook, "_user32", self.win)
        api.start()
        self.addCleanup(api.stop)
        self.events = []
        self.cleared = threading.Event()
        self.proc = hook._make_proc(
            self.cleared.set,
            lambda key: self.events.append(("down", key)),
            lambda key: self.events.append(("up", key)),
        )

    def send(self, key, message=0x100, flags=0):
        event = hook._KBDLLHOOKSTRUCT(vkCode=key, flags=flags)
        return self.proc(0, message, ctypes.addressof(event))

    def test_releases_reach_listener_while_blocking_physical_input(self):
        self.assertEqual(self.send(0xA2), 0)
        with hook.input_blocked():
            with hook.input_blocked():
                self.assertEqual(self.send(0xA0), 1)
            self.assertEqual(self.send(0xA2, 0x101), 1)
            self.assertEqual(self.send(0xA0, flags=0x10), 0)
        self.assertEqual(self.send(0xA0), 0)
        self.assertEqual(
            self.events, [("down", "ctrl_l"), ("up", "ctrl_l"), ("down", "shift_l")]
        )

    def test_clear_consumes_chord_but_not_regular_backspace(self):
        self.win.GetAsyncKeyState.return_value = 0x8000
        self.assertEqual(self.send(8), 1)
        self.assertEqual(self.send(8), 1)
        self.assertTrue(self.cleared.wait(2))
        with hook.input_blocked():
            self.assertEqual(self.send(8, 0x101), 1)
        self.win.GetAsyncKeyState.return_value = 0
        self.assertEqual(self.send(8), 0)
        self.assertEqual(self.win.keybd_event.call_count, 2)

    def test_startup_failure_propagates(self):
        self.win.SetWindowsHookExW.return_value = 0
        with self.assertRaises(OSError):
            hook.start(self.cleared.set)

    def test_stop_unhooks(self):
        quit_event = threading.Event()
        self.win.SetWindowsHookExW.return_value = 23
        self.win.GetMessageW.side_effect = lambda *_: int(not quit_event.wait(2))
        self.win.PostThreadMessageW.side_effect = lambda *_: quit_event.set() or True
        service = hook.start(self.cleared.set)
        service.stop()
        service.stop()
        self.win.UnhookWindowsHookEx.assert_called_once_with(23)


@unittest.skipUnless(sys.platform == "win32", "Windows overlay")
class OverlayTests(unittest.TestCase):
    def test_restore_focus_only_from_the_hidden_root(self):
        root = Mock()
        root.wm_frame.return_value = "0x20"
        with patch.object(overlay.ctypes, "WinDLL") as dll:
            user = dll.return_value
            user.GetForegroundWindow.side_effect = [16, 32, 16, 64]
            overlay._initialize_root(root)
            overlay._initialize_root(root)
            user.SetForegroundWindow.assert_called_once_with(16)

    def test_palette_and_window_state_are_local_to_each_preview(self):
        with (
            patch.object(overlay, "tk") as tk,
            patch.object(overlay, "_initialize_root"),
        ):
            preview = overlay._Window(Mock(), colors={"overlay_text": "#123456"})
            default = overlay._Window(Mock())
            self.assertEqual(preview.colors["overlay_text"], "#123456")
            self.assertNotEqual(default.colors["overlay_text"], "#123456")
            self.assertEqual(preview.colors["muted"], default.colors["muted"])
            preview.show("Ready", (), "")
            methods = [call[0] for call in tk.Toplevel.return_value.method_calls]
            self.assertLess(
                methods.index("update_idletasks"), methods.index("deiconify")
            )

    def test_startup_failure_propagates(self):
        with (
            patch.object(overlay.tk, "Tk", side_effect=RuntimeError("no display")),
            self.assertRaisesRegex(RuntimeError, "no display"),
        ):
            overlay.start(lambda view: None)

    def test_updates_run_on_ui_thread_before_shutdown(self):
        from queue import Queue

        pending = Queue()
        root = Mock()
        root.after.side_effect = lambda _, callback, *args: pending.put(
            (callback, args)
        )

        def loop():
            while not root.destroy.called:
                callback, args = pending.get(timeout=2)
                callback(*args)

        root.mainloop.side_effect = loop
        attached = []
        with (
            patch.object(overlay.tk, "Tk", return_value=root),
            patch.object(
                overlay._Window,
                "__init__",
                lambda window, root, *, colors: setattr(window, "root", root),
            ),
            patch.object(overlay._Window, "show") as show,
            patch.object(overlay._Window, "hide") as hide,
        ):
            service = overlay.start(attached.append)
            attached[0].show("Ready")
            attached[0].hide()
            service.stop()
            show.assert_called_once_with("Ready", (), "")
            hide.assert_called_once_with()
            root.destroy.assert_called_once()

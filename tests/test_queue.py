from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import Mock, patch

from siftr import Field, Layout, PasteQueue, WindowTarget
from siftr.desktop import DesktopKeyboard
from siftr.hotkeys import Hotkeys
from siftr.testing import RecordingKeyboard


class QueueTests(TestCase):
    def setUp(self):
        self.queue = PasteQueue(Layout(Field("value", tab=False)), report=Mock())
        self.keyboard = RecordingKeyboard()
        self.queue.enqueue({"value": "a"})

    def test_blocked_during_fetch_and_clear_afterwards(self):
        q = self.queue
        q.set_progress((1, 2))
        q.clear()
        self.assertEqual(q.paste(self.keyboard, delay=0), 0)
        self.assertEqual(self.keyboard.events, [])
        self.assertEqual(len(q), 1)
        q.set_progress(None)
        q.clear()
        self.assertEqual(len(q), 0)
        q.report.assert_called_once_with("Removed 1 row. Nothing was pasted.")

    def test_queue_remains_available_to_producers(self):
        q = self.queue

        @contextmanager
        def block():
            q.enqueue({"value": "b"})
            q.clear()
            self.assertEqual(q.paste(self.keyboard, delay=0), 0)
            yield

        self.assertEqual(q.paste(self.keyboard, block=block, delay=0), 1)
        self.assertEqual(len(q), 1)
        self.assertEqual(q.paste(self.keyboard, delay=0), 1)
        self.assertEqual(
            [v for k, v in self.keyboard.events if k == "char"], ["a", "b"]
        )

    def test_failed_paste_preserves_unfinished_rows_in_order(self):
        q = self.queue
        q.enqueue({"value": "b"})
        q.enqueue({"value": "c"})
        broken = Mock()
        broken.type.side_effect = [None, OSError()]
        with self.assertRaises(OSError):
            q.paste(broken, delay=0)
        self.assertEqual(q.paste(self.keyboard, delay=0), 2)
        self.assertEqual(
            [v for k, v in self.keyboard.events if k == "char"], ["b", "c"]
        )

    def test_bad_row_causes_no_input_or_block(self):
        self.queue.enqueue({"value": "bad\tdata"})
        block = Mock()
        with self.assertRaises(ValueError):
            self.queue.paste(self.keyboard, delay=0, block=block)
        block.assert_not_called()
        self.assertEqual(self.keyboard.events, [])
        self.assertEqual(len(self.queue), 2)

    def test_hotkeys_fire_once_per_chord_in_either_order(self):
        for first, second in (("shift_l", "ctrl_l"), ("ctrl_l", "shift_l")):
            preview = self.queue.overlay = Mock()
            paste = Mock()
            keys = Hotkeys(self.queue, paste)
            for key in (first, first, second, second, first):
                keys.handle(key, True)
            paste.assert_called_once()
            preview.show.assert_called_once()
            keys.handle(second, False)
            keys.handle(second, True)
            self.assertEqual(paste.call_count, 2)
            keys.handle("ctrl_l", False)
            self.assertTrue(preview.hide.called)

    @patch("siftr.hotkeys.foreground")
    def test_window_class_title_and_identity_must_all_match(self, fg):
        target = WindowTarget("Notes", "Editor")
        for window in [(1, "Editor", "Other"), (1, "Browser", "Notes")]:
            fg.return_value = window
            with self.assertRaises(RuntimeError):
                target.bind()
        fg.return_value = (1, "Editor", "notes.txt")
        verify = target.bind()
        verify()
        fg.return_value = (2, "Editor", "notes.txt")
        with self.assertRaises(RuntimeError):
            verify()

    def test_focus_loss_in_middle_of_text_stops_next_character(self):
        keyboard = DesktopKeyboard.__new__(DesktopKeyboard)
        keyboard._verify = Mock(side_effect=[None, RuntimeError()])
        keyboard._controller = Mock()
        keyboard._errors = (OSError,)
        with self.assertRaises(RuntimeError):
            keyboard.type("ab")
        keyboard._controller.type.assert_called_once_with("a")


class ListenerTests(TestCase):
    def test_shutdown_waits_for_input_and_discards_pending_triggers(self):
        import sys
        from threading import Event

        from siftr import hotkeys, listen

        if sys.platform != "win32":
            self.skipTest("Windows only")
        from siftr import keyboard_hook

        started, stopping = Event(), Event()
        order = []

        class SlowKeyboard(RecordingKeyboard):
            def type(self, text):
                started.set()
                if not stopping.wait(2):
                    raise RuntimeError("shutdown never began")
                order.append("typed")

        real_thread = hotkeys.ThreadPoolExecutor

        class WatchThread(real_thread):
            def shutdown(self, *args, **kwargs):
                stopping.set()
                super().shutdown(*args, **kwargs)

        q = PasteQueue(Layout(Field("x")), report=Mock())
        q.enqueue({"x": "one"})
        with (
            patch.object(hotkeys, "ThreadPoolExecutor", WatchThread),
            patch.object(keyboard_hook, "start") as start,
            patch.object(
                hotkeys, "DesktopKeyboard", return_value=SlowKeyboard()
            ) as device,
        ):
            start.return_value.stop.side_effect = lambda: order.append("stopped")
            with listen(q, show_overlay=False, delay=0):
                press = start.call_args.kwargs["on_press"]
                release = start.call_args.kwargs["on_release"]
                press("ctrl_l")
                press("shift_l")
                self.assertTrue(started.wait(2))
                q.enqueue({"x": "two"})
                release("shift_l")
                press("shift_l")
            self.assertEqual(order, ["typed", "stopped"])
            self.assertEqual(device.call_count, 1)
            self.assertEqual(q.snapshot(), ({"x": "two"},))
            self.assertFalse(keyboard_hook._input_block_active.is_set())


class FailureTests(TestCase):
    def test_only_input_errors_are_translated(self):
        from siftr.desktop import KeyboardInputError

        keyboard = DesktopKeyboard.__new__(DesktopKeyboard)
        keyboard._controller = Mock()
        keyboard._verify = None
        keyboard._errors = (OSError,)
        keyboard._controller.type.side_effect = OSError()
        with self.assertRaises(KeyboardInputError):
            keyboard.type("a")
        keyboard._controller.type.side_effect = AssertionError("broken adapter")
        with self.assertRaises(AssertionError):
            keyboard.type("b")

    def test_missing_attribute_and_mapping_key_are_record_errors(self):
        from siftr import RecordError

        for row in (object(), {}):
            with self.assertRaises(RecordError):
                Layout(Field("missing")).prepare(row)

    def test_each_manual_form_requires_a_separate_trigger(self):
        queue = PasteQueue(Layout(Field("value", tab=False), end=None))
        queue.enqueue({"value": "1"})
        queue.enqueue({"value": "2"})
        keyboard = RecordingKeyboard()
        self.assertEqual(queue.paste(keyboard, delay=0), 1)
        self.assertEqual(keyboard.events[-1], ["char", "1"])
        self.assertEqual(len(queue), 1)

    def test_listener_survives_target_failure_and_reports_unexpected_bugs(self):
        import sys
        from threading import Event

        from siftr import TargetChanged, hotkeys, listen

        if sys.platform != "win32":
            self.skipTest("Windows only")
        from siftr import keyboard_hook

        target = Mock()
        target.bind.side_effect = [
            TargetChanged("wrong window"),
            AssertionError("plugin bug"),
            None,
        ]
        sent = Event()
        device = RecordingKeyboard()
        device.type = lambda text: sent.set()
        q = PasteQueue(Layout(Field("name")), report=Mock())
        q.enqueue({"name": "ok"})
        with (
            patch.object(keyboard_hook, "start") as start,
            patch.object(hotkeys, "DesktopKeyboard", return_value=device),
            self.assertLogs("siftr.hotkeys", level="ERROR") as log,
            listen(q, target=target, delay=0, show_overlay=False),
        ):
            callbacks = start.call_args.kwargs
            callbacks["on_press"]("ctrl_l")
            for _ in range(3):
                callbacks["on_press"]("shift_l")
                callbacks["on_release"]("shift_l")
            self.assertTrue(sent.wait(2))
        q.report.assert_called_once()
        self.assertIn("wrong window", q.report.call_args.args[0])
        self.assertIn("plugin bug", log.output[0])
        self.assertEqual(len(q), 0)

    def test_completion_hook_runs_only_after_a_complete_row(self):
        seen = []
        q = PasteQueue(Layout(Field("id")), on_pasted=seen.append)
        q.enqueue({"id": "a"})
        q.enqueue({"id": "b"})
        keyboard = Mock()
        keyboard.type.side_effect = [None, OSError()]
        with self.assertRaises(OSError):
            q.paste(keyboard, delay=0)
        self.assertEqual(seen, [{"id": "a"}])
        self.assertEqual(q.snapshot(), ({"id": "b"},))

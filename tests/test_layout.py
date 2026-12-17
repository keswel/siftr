import unittest
from types import SimpleNamespace

from siftr import Field, Layout, NextRow, Skip
from siftr.testing import RecordingKeyboard

TAB = [["press", "Key.tab"], ["release", "Key.tab"]]
ENTER = [["press", "Key.enter"], ["release", "Key.enter"]]
BACK = [["press", "Key.shift"], *TAB, ["release", "Key.shift"]]


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = RecordingKeyboard()

    def test_moves_between_cells_and_rows(self):
        layout = Layout(
            Field("item"), Skip(2), Field("qty", tab=False), end=NextRow(back=2)
        )
        rows = [{"item": "A", "qty": 0}, {"item": None, "qty": 1}]
        layout.write(iter(rows), self.keyboard, delay=0)
        self.assertEqual(
            self.keyboard.events,
            [["char", "A"]]
            + TAB * 3
            + [["char", "0"]]
            + ENTER
            + BACK * 2
            + TAB * 3
            + [["char", "1"]]
            + ENTER
            + BACK * 2,
        )

    def test_formatter_reads_another_attribute(self):
        field = Field("cost", fmt=lambda value, row: f"{row.unit}{value}", tab=False)
        row = SimpleNamespace(unit="\u20ac", cost=12)
        Layout(field, end=None).write([row], self.keyboard, delay=0)
        self.assertEqual(
            self.keyboard.events, [["char", "\u20ac"], ["char", "1"], ["char", "2"]]
        )

    def test_bad_second_record_prevents_all_input(self):
        layout = Layout(Field("item"))
        for text in ("a\tb", "a\rb", "a\nb", "\x00", "\x1b", "\x7f"):
            with self.subTest(text=text):
                rows = [{"item": "ok"}, {"item": text}]
                with self.assertRaisesRegex(ValueError, "item"):
                    layout.write(rows, self.keyboard, delay=0, release_modifiers=True)
                self.assertEqual(self.keyboard.events, [])

    def test_empty_batch_does_not_release_modifiers(self):
        Layout(Field("item")).write([], self.keyboard, delay=0, release_modifiers=True)
        self.assertEqual(self.keyboard.events, [])

    def test_releases_modifiers_once_before_batch(self):
        layout = Layout(Field("item", tab=False))
        rows = [{"item": "A"}, {"item": "B"}]
        layout.write(rows, self.keyboard, delay=0, release_modifiers=True)
        keys = [
            "alt",
            "alt_l",
            "alt_r",
            "ctrl",
            "ctrl_l",
            "ctrl_r",
            "shift",
            "shift_l",
            "shift_r",
        ]
        self.assertEqual(
            self.keyboard.events,
            [["release", f"Key.{key}"] for key in keys]
            + [["char", "A"], *ENTER, ["char", "B"], *ENTER],
        )

    def test_releases_shift_if_reverse_tab_fails(self):
        class BrokenTab(RecordingKeyboard):
            def press(self, key):
                if key == "tab":
                    raise OSError("Tab failed")
                super().press(key)

        keyboard = BrokenTab()
        layout = Layout(Field("item", tab=False), end=NextRow(back=1))
        with self.assertRaisesRegex(OSError, "Tab failed"):
            layout.write([{"item": "A"}], keyboard, delay=0)
        self.assertEqual(
            keyboard.events[-2:], [["press", "Key.shift"], ["release", "Key.shift"]]
        )

    def test_invalid_navigation(self):
        with self.assertRaises(ValueError):
            Layout(Skip(1))
        with self.assertRaises(ValueError):
            Skip(0)
        for count in (-1, 1.5, True):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    Skip(count)
                with self.assertRaises(ValueError):
                    NextRow(back=count)

    def test_invalid_delay_prevents_input(self):
        for delay in (-1, float("inf"), float("nan")):
            with self.subTest(delay=delay):
                with self.assertRaises(ValueError):
                    Layout(Field("item")).write(
                        [{"item": "A"}], self.keyboard, delay=delay
                    )
                self.assertEqual(self.keyboard.events, [])

import os
import sys
from contextlib import nullcontext
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from siftr.mapping import make_layout, read_csv, validate_rows


class MappingTests(TestCase):
    def test_reject_invalid_positions(self):
        for value in (1, True, -1, 129, "3"):
            with self.assertRaises(ValueError):
                make_layout({"a": 1, "b": value}, True)

    def test_check_every_row_before_typing(self):
        with self.assertRaisesRegex(ValueError, "Row 2"):
            validate_rows([{"a": "-4"}, {"a": "  =2+2"}], {"a": 1}, True)

    def test_csv(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "data.csv"
            for data in ("x,x\na,b", "x,y\na", "x\n"):
                path.write_text(data)
                with self.assertRaises(ValueError):
                    read_csv(path)
            path.write_text('x,y\n"one,two",003', encoding="utf-8-sig")
            self.assertEqual(read_csv(path), [{"x": "one,two", "y": "003"}])


@skipUnless(find_spec("PySide6"), "Optional GUI")
class StudioTests(TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from siftr.studio import QApplication, Studio

        self.app = QApplication.instance() or QApplication([])
        self.window = Studio()
        self.addCleanup(self.window.close)

    def test_mapping_and_partial_completion(self):
        w = self.window
        w.sample()
        self.assertEqual(w.positions(), {"Item": 1, "Quantity": 3})
        w.apply_profile(
            {"positions": {"Item": 2, "Quantity": 1}, "target": "Sales", "mode": "Form"}
        )
        with patch("siftr.studio.listen", return_value=nullcontext()):
            w.activate()
            self.assertIsNotNone(w.queue, w.status.text())
            w.done(None)
            w.disarm()
            w.disarm()
            self.assertEqual(w.grid.rowCount(), 1)
            self.assertEqual(w.grid.item(0, 0).text(), "Notebook")

    def test_default_ocr_and_review(self):
        w = self.window
        self.assertEqual(w.ocr.isChecked(), sys.platform == "win32")
        w.set_rows(
            [
                {
                    "vendor": "Paper",
                    "invoice_number": "I-123",
                    "invoice_date": "2026-01-01",
                    "due_date": "2026-01-20",
                    "total": "12.00",
                }
            ],
            "sample",
            "Windows OCR",
        )
        w.title.setText("Sales")
        w.review.setChecked(True)
        w.grid.item(0, 4).setText("14.00")
        self.assertFalse(w.review.isChecked())
        with patch("siftr.studio.listen", return_value=nullcontext()) as listener:
            w.activate()
            listener.assert_not_called()
            w.review.setChecked(True)
            w.activate()
            listener.assert_called_once()

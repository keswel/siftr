import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from siftr.invoice import FIELDS, extract, parse, validate

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "invoice.pdf"
EXPECTED = {
    "vendor": "Northpine Paper",
    "invoice_number": "INV-2048",
    "invoice_date": "2026-10-02",
    "due_date": "2026-11-01",
    "total": "324.00",
}


class InvoiceTests(TestCase):
    def test_amounts_and_dates(self):
        row, warnings = parse(
            "Supplier: Sample\nInvoice #: I-7\nInvoice date: Oct 2, 2026\n"
            "Due date: November 1, 2026\nSubtotal: $1,100.00\n"
            "Tax: $134.56\nTotal: USD 1,234.56\nBalance due: $1234.56"
        )
        self.assertEqual(
            row, dict(EXPECTED, vendor="Sample", invoice_number="I-7", total="1234.56")
        )
        self.assertFalse(warnings)

    def test_ambiguous_amounts_are_never_selected(self):
        for text in [
            "Total: $100.00\nAmount due: $75",
            "Grand total: $10.00 or $9",
            "Total: 5,99",
            "Subtotal: $14.00",
            "Total: EUR 8.90",
        ]:
            with self.subTest(text=text):
                row, warnings = parse(text)
                self.assertEqual(row["total"], "")
                self.assertTrue(any("total" in msg.lower() for msg in warnings))

    def test_review_rejects_invalid_or_unsafe_corrections(self):
        for field, value in [
            ("invoice_date", "01/02/2026"),
            ("due_date", "2026-02-30"),
            ("due_date", "2026-09-01"),
            ("vendor", " =SUM(A1:A2)"),
            ("invoice_number", "4\t5"),
            ("total", "$200"),
            ("total", "0.00"),
        ]:
            with self.subTest(field=field, value=value):
                self.assertTrue(validate({**EXPECTED, field: value}))
        self.assertEqual(validate(EXPECTED), [])

    def test_missing_values_can_be_corrected(self):
        row, warnings = parse("")
        self.assertEqual(tuple(row), FIELDS)
        self.assertTrue(warnings)
        self.assertTrue(validate(row))
        row.update(EXPECTED)
        self.assertFalse(validate(row))


@skipUnless(find_spec("pypdf"), "Requires the PDF reader")
class PDFTests(TestCase):
    def test_pdf_text_does_not_run_ocr(self):
        with patch("siftr.invoice._recognize", side_effect=AssertionError):
            self.assertEqual(extract(SAMPLE, ocr=False), (EXPECTED, []))

    def test_unreadable_pdf(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "empty.pdf"
            path.touch()
            with self.assertRaises(ValueError):
                extract(path, ocr=False)

    def test_blank_page(self):
        from pypdf import PdfWriter

        with TemporaryDirectory() as directory:
            path = Path(directory) / "empty.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=500, height=700)
            writer.write(path)
            row, warnings = extract(path, ocr=False)
            self.assertFalse(any(row.values()))
            self.assertIn("No text found", warnings[0])

    @skipUnless(
        sys.platform == "win32" and find_spec("winrt") and find_spec("pypdfium2"),
        "Windows OCR required",
    )
    def test_windows_ocr_is_default(self):
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_user_profile_languages()
        if not engine or not engine.recognizer_language.language_tag.startswith("en"):
            self.skipTest("This sample requires Windows English OCR")
        row, warnings = extract(SAMPLE)
        self.assertIn("Windows OCR", warnings[0])
        self.assertEqual(row, EXPECTED)

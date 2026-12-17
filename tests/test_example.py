from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase

from siftr.example import Inventory, main
from siftr.testing import RecordingKeyboard


class InventoryTests(TestCase):
    def test_csv_headers_control_field_order(self):
        keyboard = RecordingKeyboard()
        Inventory(StringIO('quantity,item\n0,"A,B"\n')).write(keyboard, delay=0)
        tab = [["press", "Key.tab"], ["release", "Key.tab"]]
        self.assertEqual(
            keyboard.events,
            [["char", "A"], ["char", ","], ["char", "B"]]
            + tab * 2
            + [["char", "0"], ["press", "Key.enter"], ["release", "Key.enter"]],
        )

    def test_preview(self):
        output = StringIO()
        with redirect_stdout(output):
            main()
        self.assertEqual(
            output.getvalue(),
            "Pencil<Tab><Tab>12<Enter>\nNotebook<Tab><Tab>3<Enter>\n",
        )

    def test_invalid_csv_never_emits_partial_output(self):
        for csv in (
            "a,b\n1,2",
            "item,item,quantity\na,b,c",
            "item,quantity\na,1\nb",
            "item,quantity\na,1,2",
            "item,quantity\n=1+1,2",
            "item,quantity\nb,",
        ):
            keyboard = RecordingKeyboard()
            with self.assertRaises(ValueError):
                Inventory(StringIO(csv)).write(keyboard, delay=0)
            self.assertFalse(keyboard.events)

    def test_file_preview_reads_utf8_bom(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "stock.csv"
            path.write_text("item,quantity\nCaf\u00e9,2\n", encoding="utf-8-sig")
            out = StringIO()
            with redirect_stdout(out):
                main([str(path)])
            self.assertEqual(out.getvalue(), "Caf\u00e9<Tab><Tab>2<Enter>\n")

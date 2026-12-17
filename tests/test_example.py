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

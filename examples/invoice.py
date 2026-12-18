"""Preview a five-column invoice register using synthetic, reviewed CSV data."""

from csv import DictReader
from pathlib import Path

from siftr import Field, Layout, Plugin
from siftr.testing import RecordingKeyboard


class InvoiceRegister(Plugin):
    layout = Layout(
        Field("vendor"),
        Field("invoice_number"),
        Field("invoice_date"),
        Field("due_date"),
        Field("total", tab=False),
    )

    def records(self):
        with (
            Path(__file__)
            .with_suffix(".csv")
            .open(encoding="utf-8-sig", newline="") as stream
        ):
            yield from DictReader(stream, strict=True)


if __name__ == "__main__":
    keyboard = RecordingKeyboard()
    InvoiceRegister().write(keyboard, delay=0)
    for event, value in keyboard.events:
        if event == "char":
            print(value, end="")
        elif event == "press":
            print("<Tab>" if value == "Key.tab" else "<Enter>\n", end="")

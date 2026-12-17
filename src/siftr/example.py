"""Preview a CSV file or queue it for a named desktop Excel workbook."""

import argparse
from csv import DictReader, Error
from io import StringIO
from pathlib import Path
from typing import TextIO

from . import Field, Layout, PasteQueue, Plugin, Skip, TerminalUI, WindowTarget, listen
from .testing import RecordingKeyboard

_SAMPLE = "item,quantity\nPencil,12\nNotebook,3\n"


class Inventory(Plugin):
    """Read item and quantity from a CSV stream and leave the middle cell alone."""

    layout = Layout(Field("item"), Skip(1), Field("quantity", tab=False))

    def __init__(self, stream: TextIO):
        self.stream = stream

    def records(self):
        reader = DictReader(self.stream, strict=True)
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers) or not {"item", "quantity"} <= set(
            headers
        ):
            raise ValueError("Expected unique headers including item and quantity")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Wrong column count at line {reader.line_num}")
            for field in ("item", "quantity"):
                value = row[field].strip()
                if (
                    not value
                    or value.startswith(("=", "+", "@"))
                    or (value.startswith("-") and not value[1:].isdecimal())
                ):
                    raise ValueError(
                        f"Expected plain {field} at line {reader.line_num}"
                    )
            yield row


def main(argv=()):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?")
    parser.add_argument(
        "--excel", metavar="TITLE", help="Enable hotkeys for this workbook title"
    )
    args = parser.parse_args(argv)
    ui = TerminalUI()
    try:
        with (
            args.csv.open(encoding="utf-8-sig", newline="")
            if args.csv
            else StringIO(_SAMPLE)
        ) as stream:
            rows = list(Inventory(stream).records())
        if args.excel is not None:
            if not rows:
                parser.error("No rows to paste")
            for row in rows:
                Inventory.layout.prepare(row)
            target = WindowTarget(args.excel, "XLMAIN")
            queue = PasteQueue(Inventory.layout, report=ui.report)
            for row in rows:
                queue.enqueue(row)
            with listen(queue, target=target):
                ui.report(
                    f"{len(queue)} rows ready. Select the first cell in {args.excel}."
                )
                ui.ask("Left Ctrl + Left Shift pastes. Press Enter here to quit. ")
            return
        keyboard = RecordingKeyboard()
        Inventory.layout.write(rows, keyboard, delay=0)
    except (OSError, ValueError, ImportError, Error) as exc:
        parser.error(str(exc))
    keys = {"Key.tab": "<Tab>", "Key.enter": "<Enter>\n"}
    for event, value in keyboard.events:
        if event == "char":
            print(value, end="")
        elif event == "press":
            print(keys[value], end="")


if __name__ == "__main__":
    main(None)

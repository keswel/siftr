"""Preview a CSV inventory on a recording keyboard."""

from csv import DictReader
from io import StringIO
from typing import TextIO

from . import Field, Layout, Plugin, Skip
from .testing import RecordingKeyboard


class Inventory(Plugin):
    """Read item and quantity from a CSV stream and leave the middle cell alone."""

    layout = Layout(Field("item"), Skip(1), Field("quantity", tab=False))

    def __init__(self, stream: TextIO):
        self.stream = stream

    def records(self):
        return DictReader(self.stream)


def main() -> None:
    inventory = Inventory(StringIO("item,quantity\nPencil,12\nNotebook,3\n"))
    keyboard = RecordingKeyboard()
    inventory.write(keyboard, delay=0)
    keys = {"Key.tab": "<Tab>", "Key.enter": "<Enter>\n"}
    for event, value in keyboard.events:
        if event == "char":
            print(value, end="")
        elif event == "press":
            print(keys[value], end="")


if __name__ == "__main__":
    main()

"""Preview one service ticket per paste. Leave submission to the operator."""

from csv import DictReader
from pathlib import Path

from siftr import Field, Layout, PasteQueue, Plugin
from siftr.testing import RecordingKeyboard


class RepairForm(Plugin):
    layout = Layout(
        Field("ticket"), Field("device"), Field("issue", tab=False), end=None
    )

    def records(self):
        with (
            Path(__file__)
            .with_suffix(".csv")
            .open(encoding="utf-8-sig", newline="") as stream
        ):
            yield from DictReader(stream, strict=True)


if __name__ == "__main__":
    plugin = RepairForm()
    queue = PasteQueue(plugin.layout)
    for ticket in plugin.records():
        queue.enqueue(ticket)
    while queue:
        keyboard = RecordingKeyboard()
        queue.paste(keyboard, delay=0)
        print(
            "".join(
                value if event == "char" else f"<{value.removeprefix('Key.').title()}>"
                for event, value in keyboard.events
                if event != "release"
            )
        )

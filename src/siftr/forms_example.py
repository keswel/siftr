"""Preview one service desk form per ticket without pressing Submit."""

from typing import ClassVar

from . import UI, BatchRunner, Field, Layout, PasteQueue, Plugin, TerminalUI, checks
from .testing import RecordingKeyboard


class Repairs(Plugin):
    """Look up tickets locally and leave the cursor in the issue field."""

    name = "Repair intake"
    id_label = "Ticket"
    checks = (checks.repeated,)
    layout = Layout(
        Field("ticket"), Field("device"), Field("issue", tab=False), end=None
    )
    tickets: ClassVar[dict[str, tuple[str, str]]] = {
        "R1": ("Printer", "Paper jam"),
        "R2": ("Tablet", "Cracked screen"),
    }

    def fetch(self, record_id, session):
        device, issue = self.tickets[record_id]
        return {"ticket": record_id, "device": device, "issue": issue}


def preview(ui: UI) -> None:
    plugin = Repairs()
    line = ui.ask("Ticket IDs separated by spaces (try R1 R2 R1): ")
    ticket_ids = line.removeprefix("\ufeff").upper().split()
    unknown = [value for value in ticket_ids if value not in plugin.tickets]
    if unknown:
        ui.report(f"Unknown tickets: {', '.join(unknown)}")
        return
    accepted = plugin.review(ticket_ids, ui)
    if not accepted:
        ui.report("No forms prepared.")
        return

    queue = PasteQueue(plugin.layout, report=ui.report)
    runner = BatchRunner(plugin, ui, plugin.login(ui), queue)
    # Each ticket starts on a fresh form. No keystroke submits the previous one.
    runner.run(accepted)
    while queue:
        keyboard = RecordingKeyboard()
        queue.paste(keyboard, delay=0)
        ui.report(
            "".join(
                value if event == "char" else f"<{value.removeprefix('Key.').title()}>"
                for event, value in keyboard.events
                if event != "release"
            )
        )


if __name__ == "__main__":
    preview(TerminalUI())

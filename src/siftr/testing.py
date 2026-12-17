class RecordingKeyboard:
    """Collect JSON-compatible events without touching the system keyboard."""

    def __init__(self):
        self.events: list[list[str]] = []

    def type(self, text: str) -> None:
        self.events.extend(["char", char] for char in text)

    def press(self, key: str) -> None:
        self.events.append(["press", "Key." + key])

    def release(self, key: str) -> None:
        self.events.append(["release", "Key." + key])

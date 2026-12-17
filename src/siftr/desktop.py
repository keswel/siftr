class DesktopKeyboard:
    """Send input to the focused application using the optional keyboard extra."""

    def __init__(self):
        from pynput.keyboard import Controller, Key

        self._controller = Controller()
        self._keys = Key

    def type(self, text: str) -> None:
        self._controller.type(text)

    def press(self, key: str) -> None:
        self._controller.press(self._keys[key])

    def release(self, key: str) -> None:
        self._controller.release(self._keys[key])

from contextlib import contextmanager


class KeyboardInputError(OSError):
    """The desktop could not deliver a character or navigation key."""


class DesktopKeyboard:
    """Send input to the focused application using the optional keyboard extra."""

    @staticmethod
    def require_backend():
        try:
            import pynput.keyboard
        except ModuleNotFoundError as exc:
            raise ImportError("Install siftr[keyboard] for desktop input") from exc
        return pynput.keyboard

    def __init__(self, *, verify=None):
        backend = self.require_backend()

        self._controller = backend.Controller()
        self._keys = backend.Key
        self._verify = verify
        self._errors = (
            backend.Controller.InvalidCharacterException,
            backend.Controller.InvalidKeyException,
            OSError,
        )

    @contextmanager
    def _sending(self):
        try:
            yield
        except self._errors as exc:
            raise KeyboardInputError("Keyboard input failed.") from exc

    def type(self, text: str) -> None:
        with self._sending():
            if self._verify is None:
                self._controller.type(text)
                return
            for char in text:
                self._verify()
                self._controller.type(char)

    def press(self, key: str) -> None:
        if self._verify:
            self._verify()
        with self._sending():
            self._controller.press(self._keys[key])

    def release(self, key: str) -> None:
        with self._sending():
            self._controller.release(self._keys[key])

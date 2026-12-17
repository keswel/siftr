"""Prompts and feedback for interactive plugins."""

from getpass import getpass
from typing import Protocol

from .checks import Choice


class UI(Protocol):
    def ask(self, prompt: str, *, secret: bool = False) -> str: ...
    def report(self, message: str) -> None: ...
    def confirm(self, prompt: str) -> Choice: ...


class TerminalUI:
    def ask(self, prompt: str, *, secret: bool = False) -> str:
        return getpass(prompt) if secret else input(prompt)

    def report(self, message: str) -> None:
        print(message)

    def confirm(self, prompt: str) -> Choice:
        while True:
            answer = self.ask(f"{prompt} [y]es / [n]o / [c]ancel: ").strip().lower()
            if answer in ("yes", "y"):
                return "y"
            if answer in ("no", "n"):
                return "n"
            if answer in ("cancel", "c"):
                return "c"
            self.report("Please type Y, N, or C.")

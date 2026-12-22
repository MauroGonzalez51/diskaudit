from contextlib import contextmanager
from typing import Iterator

import questionary
from rich.console import Console


class ConsoleOutput:
    def write(self, line: str) -> None:
        print(line)


class QuestionaryPrompt:
    def confirm(self, message: str) -> bool:
        return bool(questionary.confirm(message, default=False).ask())


class AutoYesPrompt:
    def confirm(self, message: str) -> bool:
        return True


class SpinnerProgress:
    """Rich spinner. Disabled automatically when stdout is not a terminal."""

    def __init__(self) -> None:
        self._console = Console()

    @contextmanager
    def task(self, label: str) -> Iterator[None]:
        with self._console.status(label):
            yield

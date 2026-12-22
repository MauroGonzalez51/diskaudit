"""Ports: what the core needs from the outside world."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str


@dataclass(frozen=True)
class DiskUsage:
    total: int
    used: int
    free: int


class SystemPort(Protocol):
    def capture(self, cmd: list[str]) -> CommandResult:
        """Run a read-only command and return its output."""
        ...

    def run(self, cmd: list[str], sudo: bool = False) -> None:
        """Run a mutating command. Raise on failure."""
        ...

    def path_size(self, path: str) -> int: ...
    def file_size(self, path: str) -> int: ...
    def listdir(self, path: str) -> list[str]: ...
    def isdir(self, path: str) -> bool: ...
    def has_binary(self, name: str) -> bool: ...
    def running_kernel(self) -> str: ...
    def home(self) -> str: ...
    def disk_usage(self, path: str = "/") -> DiskUsage: ...


class PromptPort(Protocol):
    def confirm(self, message: str) -> bool: ...


class OutputPort(Protocol):
    def write(self, line: str) -> None: ...


class ProgressPort(Protocol):
    def task(self, label: str) -> AbstractContextManager[None]:
        """Show activity (e.g. a spinner) while the block runs."""
        ...

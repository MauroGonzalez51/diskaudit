"""Domain: pure types. Depends on nothing but ports."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from .ports import SystemPort


def human(n: int) -> str:
    size = float(n)
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{int(size)}B" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{n}B"


@dataclass
class Finding:
    applicable: bool
    summary: str
    reclaimable: int = 0
    items: list[str] = field(default_factory=list)


class Step(ABC):
    """One cleanup unit. check() inspects only; run() acts."""

    name: ClassVar[str]
    description: ClassVar[str]
    needs_root: ClassVar[bool] = False
    destructive: ClassVar[bool] = False  # only runs when named explicitly

    def __init__(self, system: SystemPort) -> None:
        self.system = system

    @abstractmethod
    def check(self) -> Finding: ...

    @abstractmethod
    def run(self, finding: Finding) -> None: ...

    def act(self, cmd: list[str]) -> None:
        self.system.run(cmd, sudo=self.needs_root)

import os
import platform
import shutil
import subprocess

from ..ports import CommandResult, DiskUsage


class LocalSystem:
    def capture(self, cmd: list[str]) -> CommandResult:
        r = subprocess.run(cmd, capture_output=True, text=True)
        return CommandResult(r.returncode, r.stdout)

    def run(self, cmd: list[str], sudo: bool = False) -> None:
        if sudo and os.geteuid() != 0:
            cmd = ["sudo", *cmd]
        print(f"  $ {' '.join(cmd)}")
        subprocess.run(cmd, check=True)

    def path_size(self, path: str) -> int:
        if not os.path.exists(path):
            return 0
        out = self.capture(["du", "-sbx", path]).stdout
        return int(out.split()[0]) if out.strip() else 0

    def file_size(self, path: str) -> int:
        try:
            return os.path.getsize(path)
        except OSError:
            return 0

    def listdir(self, path: str) -> list[str]:
        try:
            return os.listdir(path)
        except OSError:
            return []

    def isdir(self, path: str) -> bool:
        return os.path.isdir(path)

    def has_binary(self, name: str) -> bool:
        return shutil.which(name) is not None

    def running_kernel(self) -> str:
        return platform.release()

    def home(self) -> str:
        return os.path.expanduser("~")

    def disk_usage(self, path: str = "/") -> DiskUsage:
        u = shutil.disk_usage(path)
        return DiskUsage(u.total, u.used, u.free)


class DryRunSystem(LocalSystem):
    """Reads pass through; mutations are only printed."""

    def run(self, cmd: list[str], sudo: bool = False) -> None:
        print(f"  [dry-run] {'sudo ' if sudo else ''}{' '.join(cmd)}")

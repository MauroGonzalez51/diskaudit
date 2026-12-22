"""Predefined steps. Registration order is execution order. Uses ports only."""

import re

from .domain import Finding, Step, human
from .ports import SystemPort

MODULES_DIR = "/usr/lib/modules"

REGISTRY: dict[str, type[Step]] = {}


def register(cls: type[Step]) -> type[Step]:
    REGISTRY[cls.name] = cls
    return cls


@register
class PacmanCache(Step):
    name = "pacman-cache"
    description = "Delete old package versions from /var/cache/pacman/pkg (keep 1)"
    needs_root = True
    keep = 1

    def check(self) -> Finding:
        if not self.system.has_binary("paccache"):
            return Finding(False, "paccache missing (pacman-contrib)")
        out = self.system.capture(["paccache", "-dvk", str(self.keep)]).stdout
        files = [l.strip() for l in out.splitlines() if l.startswith("/")]
        size = sum(self.system.file_size(f) for f in files)
        return Finding(bool(files), f"{len(files)} old package files", size, files)

    def run(self, finding: Finding) -> None:
        self.act(["paccache", "-rk", str(self.keep)])


@register
class JournalVacuum(Step):
    name = "journal"
    description = "Shrink systemd journal"
    needs_root = True
    limit_mb = 200

    def check(self) -> Finding:
        size = self.system.path_size("/var/log/journal")
        extra = max(0, size - self.limit_mb * 1024 * 1024)
        return Finding(extra > 0, f"journal {human(size)}, limit {self.limit_mb}M", extra)

    def run(self, finding: Finding) -> None:
        self.act(["journalctl", f"--vacuum-size={self.limit_mb}M"])


@register
class OrphanKernelModules(Step):
    name = "kernel-modules"
    description = f"Delete {MODULES_DIR}/* not owned by any package (never the running kernel)"
    needs_root = True

    def _owned(self, path: str) -> bool:
        return self.system.capture(["pacman", "-Qo", path]).returncode == 0

    def check(self) -> Finding:
        running = self.system.running_kernel()
        dirs = [
            full
            for d in sorted(self.system.listdir(MODULES_DIR))
            if d != running and self.system.isdir(full := f"{MODULES_DIR}/{d}") and not self._owned(full)
        ]
        size = sum(self.system.path_size(d) for d in dirs)
        return Finding(bool(dirs), f"{len(dirs)} orphan module dirs", size, dirs)

    def run(self, finding: Finding) -> None:
        for d in finding.items:
            if self._owned(d):  # re-verify right before deleting
                continue
            self.act(["rm", "-rf", "--", d])


@register
class DkmsStale(Step):
    name = "dkms"
    description = "Remove DKMS entries for kernels no longer in /usr/lib/modules"
    needs_root = True
    _line = re.compile(r"^([^/,\s]+/[^,\s]+), ([^,]+), ([^:]+):")

    def check(self) -> Finding:
        if not self.system.has_binary("dkms"):
            return Finding(False, "dkms missing")
        present = set(self.system.listdir(MODULES_DIR))
        stale = []
        for line in self.system.capture(["dkms", "status"]).stdout.splitlines():
            m = self._line.match(line)
            if m and m[2] not in present:
                stale.append(f"{m[1]} -k {m[2]}")
        return Finding(bool(stale), f"{len(stale)} stale DKMS entries", 0, stale)

    def run(self, finding: Finding) -> None:
        for item in finding.items:
            mod, _, kernel = item.partition(" -k ")
            self.act(["dkms", "remove", mod, "-k", kernel])


@register
class PacmanOrphans(Step):
    name = "pacman-orphans"
    description = "Remove unneeded dependency packages (pacman -Qdtq)"
    needs_root = True

    def check(self) -> Finding:
        pkgs = self.system.capture(["pacman", "-Qdtq"]).stdout.split()
        return Finding(bool(pkgs), f"{len(pkgs)} orphan packages", 0, pkgs)

    def run(self, finding: Finding) -> None:
        self.act(["pacman", "-Rns", "--noconfirm", *finding.items])


@register
class FlatpakUnused(Step):
    name = "flatpak"
    description = "Remove unused flatpak runtimes"
    needs_root = True

    def check(self) -> Finding:
        if not self.system.has_binary("flatpak"):
            return Finding(False, "flatpak missing")
        out = self.system.capture(["flatpak", "uninstall", "--unused", "--system", "--assumeno"]).stdout
        items = [l.strip() for l in out.splitlines() if re.match(r"^\s*\d+\.", l)]
        return Finding(bool(items), f"{len(items)} unused runtimes", 0, items)

    def run(self, finding: Finding) -> None:
        self.act(["flatpak", "uninstall", "--unused", "--system", "-y"])


class CommandStep(Step):
    """Ad-hoc step from the CLI: check cmd lists items (exit 0 + output = applicable)."""

    def __init__(self, system: SystemPort, name: str, check_cmd: str, run_cmd: str) -> None:
        super().__init__(system)
        self.name = name
        self.description = f"custom: {run_cmd}"
        self.check_cmd = check_cmd
        self.run_cmd = run_cmd

    def check(self) -> Finding:
        r = self.system.capture(["sh", "-c", self.check_cmd])
        items = r.stdout.splitlines()
        return Finding(r.returncode == 0 and bool(items), f"{len(items)} lines from check", 0, items)

    def run(self, finding: Finding) -> None:
        self.act(["sh", "-c", self.run_cmd])

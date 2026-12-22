"""Predefined steps. Registration order is execution order. Uses ports only."""

import re
from typing import ClassVar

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


def _parse_size(text: str) -> int:
    """Docker-style sizes ('1.2GB', '300kB'), decimal units."""
    m = re.match(r"\s*([\d.]+)\s*([kKMGT]?)B", text)
    if not m:
        return 0
    mult = {"": 1, "k": 10**3, "K": 10**3, "M": 10**6, "G": 10**9, "T": 10**12}[m[2]]
    return int(float(m[1]) * mult)


class PathStep(Step):
    """Delete a directory under $HOME, or only its contents."""

    rel_path: ClassVar[str]
    contents_only: ClassVar[bool] = False

    def _path(self) -> str:
        return f"{self.system.home()}/{self.rel_path}"

    def _children(self) -> list[str]:
        path = self._path()
        return [f"{path}/{c}" for c in self.system.listdir(path)]

    def check(self) -> Finding:
        children = self._children()
        sizes = sorted(((self.system.path_size(c), c) for c in children), reverse=True)
        total = sum(s for s, _ in sizes)
        items = [f"{human(s)}  {c}" for s, c in sizes[:10]]
        return Finding(bool(children) and total > 0, f"{human(total)} in ~/{self.rel_path}", total, items)

    def run(self, finding: Finding) -> None:
        if self.contents_only:
            children = self._children()
            if children:
                self.act(["rm", "-rf", "--", *children])
        else:
            self.act(["rm", "-rf", "--", self._path()])


@register
class HomeCache(PathStep):
    name = "home-cache"
    description = "Empty ~/.cache (apps rebuild it)"
    rel_path = ".cache"
    contents_only = True


@register
class GradleCache(PathStep):
    name = "gradle"
    description = "Delete ~/.gradle/caches (next build re-downloads)"
    rel_path = ".gradle/caches"


@register
class CargoRegistry(PathStep):
    name = "cargo"
    description = "Delete ~/.cargo/registry (next build re-downloads)"
    rel_path = ".cargo/registry"


@register
class MavenRepo(PathStep):
    name = "maven"
    description = "Delete ~/.m2/repository (next build re-downloads)"
    rel_path = ".m2/repository"


@register
class Trash(PathStep):
    name = "trash"
    description = "Empty ~/.local/share/Trash"
    rel_path = ".local/share/Trash"
    contents_only = True


@register
class NpmCache(Step):
    name = "npm"
    description = "npm cache clean --force"

    def check(self) -> Finding:
        if not self.system.has_binary("npm"):
            return Finding(False, "npm missing")
        size = self.system.path_size(f"{self.system.home()}/.npm/_cacache")
        return Finding(size > 0, f"npm cache {human(size)}", size)

    def run(self, finding: Finding) -> None:
        self.act(["npm", "cache", "clean", "--force"])


@register
class UvCache(Step):
    name = "uv"
    description = "uv cache prune (removes only unused entries)"

    def check(self) -> Finding:
        if not self.system.has_binary("uv"):
            return Finding(False, "uv missing")
        path = self.system.capture(["uv", "cache", "dir"]).stdout.strip()
        size = self.system.path_size(path) if path else 0
        return Finding(size > 0, f"uv cache {human(size)} (prune frees only unused part)", 0)

    def run(self, finding: Finding) -> None:
        self.act(["uv", "cache", "prune"])


@register
class Coredumps(Step):
    name = "coredumps"
    description = "Delete systemd coredumps"
    needs_root = True
    path = "/var/lib/systemd/coredump"

    def check(self) -> Finding:
        files = [f"{self.path}/{f}" for f in self.system.listdir(self.path)]
        size = sum(self.system.file_size(f) for f in files)
        return Finding(bool(files), f"{len(files)} coredumps", size, files[:20])

    def run(self, finding: Finding) -> None:
        files = [f"{self.path}/{f}" for f in self.system.listdir(self.path)]
        if files:
            self.act(["rm", "-f", "--", *files])


@register
class DockerPrune(Step):
    name = "docker"
    description = "Prune stopped containers, dangling images and build cache (not volumes)"

    def check(self) -> Finding:
        if not self.system.has_binary("docker"):
            return Finding(False, "docker missing")
        r = self.system.capture(
            ["docker", "system", "df", "--format", "{{.Type}}\t{{.Size}}\t{{.Reclaimable}}"]
        )
        if r.returncode != 0:
            return Finding(False, "docker unavailable (daemon down or no permission)")
        items, total = [], 0
        for line in r.stdout.splitlines():
            kind, size, reclaim = (line.split("\t") + ["", "", ""])[:3]
            items.append(f"{kind}: {size} ({reclaim} reclaimable)")
            if kind != "Local Volumes":
                total += _parse_size(reclaim)
        return Finding(total > 0, "docker reclaimable (excluding volumes)", total, items)

    def run(self, finding: Finding) -> None:
        self.act(["docker", "system", "prune", "-f"])


@register
class DockerVolumes(Step):
    name = "docker-volumes"
    description = "DESTRUCTIVE: delete unused docker volumes (data loss)"
    destructive = True

    def check(self) -> Finding:
        if not self.system.has_binary("docker"):
            return Finding(False, "docker missing")
        r = self.system.capture(["docker", "volume", "ls", "-q", "-f", "dangling=true"])
        if r.returncode != 0:
            return Finding(False, "docker unavailable (daemon down or no permission)")
        vols = r.stdout.split()
        return Finding(bool(vols), f"{len(vols)} unused volumes", 0, vols)

    def run(self, finding: Finding) -> None:
        self.act(["docker", "volume", "prune", "-f"])


@register
class BigFiles(Step):
    """Report only: never applicable, so clean never touches anything."""

    name = "big-files"
    description = "List largest files in $HOME (report only)"
    min_mb = 500

    def check(self) -> Finding:
        r = self.system.capture(
            ["find", self.system.home(), "-xdev", "-type", "f", "-size", f"+{self.min_mb}M", "-printf", "%s %p\n"]
        )
        rows = sorted(
            ((int(l.split(" ", 1)[0]), l.split(" ", 1)[1]) for l in r.stdout.splitlines() if " " in l),
            reverse=True,
        )
        return Finding(False, f"{len(rows)} files over {self.min_mb}M (report only)", 0,
                       [f"{human(s)}  {p}" for s, p in rows[:15]])

    def run(self, finding: Finding) -> None:
        pass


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

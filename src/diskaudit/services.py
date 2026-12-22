"""Application use cases. Depend on domain + ports only."""

from .domain import Finding, Step, human
from .ports import OutputPort, ProgressPort, PromptPort, SystemPort


def _disk_lines(system: SystemPort, disks: list[str]) -> list[str]:
    lines, seen = [], set()
    for path in disks:
        u = system.disk_usage(path)
        if u in seen:  # same filesystem listed twice (e.g. /home not a separate mount)
            continue
        seen.add(u)
        lines.append(f"{path} : {human(u.used)} used of {human(u.total)} ({u.used * 100 // u.total}%), {human(u.free)} free")
    return lines


def _show(out: OutputPort, step: Step, f: Finding, verbose: bool) -> None:
    mark = "+" if f.applicable else "-"
    rec = f"  reclaim ~{human(f.reclaimable)}" if f.reclaimable else ""
    out.write(f"[{mark}] {step.name}: {f.summary}{rec}")
    if verbose:
        for item in f.items[:20]:
            out.write(f"      {item}")
        if len(f.items) > 20:
            out.write(f"      ... +{len(f.items) - 20} more")


class ReportService:
    def __init__(self, system: SystemPort, out: OutputPort, progress: ProgressPort, disks: list[str]) -> None:
        self.system, self.out, self.progress, self.disks = system, out, progress, disks

    def execute(self, steps: list[Step], verbose: bool = False) -> None:
        for line in _disk_lines(self.system, self.disks):
            self.out.write(line)
        total = 0
        for step in steps:
            with self.progress.task(f"Checking {step.name}..."):
                f = step.check()
            _show(self.out, step, f, verbose)
            total += f.reclaimable
        self.out.write(f"known reclaimable: ~{human(total)}")


class CleanService:
    def __init__(
        self, system: SystemPort, out: OutputPort, prompt: PromptPort, progress: ProgressPort, disks: list[str]
    ) -> None:
        self.system, self.out, self.prompt, self.progress, self.disks = system, out, prompt, progress, disks

    def execute(self, steps: list[Step]) -> None:
        for line in _disk_lines(self.system, self.disks):
            self.out.write(line)
        for step in steps:
            with self.progress.task(f"Checking {step.name}..."):
                f = step.check()
            _show(self.out, step, f, verbose=True)
            if not f.applicable:
                continue
            if not self.prompt.confirm(f"Run '{step.name}'?{' (DESTRUCTIVE)' if step.destructive else ''}"):
                self.out.write("  skipped")
                continue
            try:
                step.run(f)
            except Exception as e:  # one failed step must not block the rest
                self.out.write(f"  FAILED: {e}")
        for line in _disk_lines(self.system, self.disks):
            self.out.write(line)

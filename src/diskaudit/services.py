"""Application use cases. Depend on domain + ports only."""

from .domain import Finding, Step, human
from .ports import OutputPort, PromptPort, SystemPort


def _disk_line(system: SystemPort) -> str:
    u = system.disk_usage("/")
    return f"/ : {human(u.used)} used of {human(u.total)} ({u.used * 100 // u.total}%), {human(u.free)} free"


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
    def __init__(self, system: SystemPort, out: OutputPort) -> None:
        self.system, self.out = system, out

    def execute(self, steps: list[Step], verbose: bool = False) -> None:
        self.out.write(_disk_line(self.system))
        total = 0
        for step in steps:
            f = step.check()
            _show(self.out, step, f, verbose)
            total += f.reclaimable
        self.out.write(f"known reclaimable: ~{human(total)}")


class CleanService:
    def __init__(self, system: SystemPort, out: OutputPort, prompt: PromptPort) -> None:
        self.system, self.out, self.prompt = system, out, prompt

    def execute(self, steps: list[Step]) -> None:
        self.out.write(_disk_line(self.system))
        for step in steps:
            f = step.check()
            _show(self.out, step, f, verbose=True)
            if not f.applicable:
                continue
            if not self.prompt.confirm(f"Run '{step.name}'?"):
                self.out.write("  skipped")
                continue
            try:
                step.run(f)
            except Exception as e:  # one failed step must not block the rest
                self.out.write(f"  FAILED: {e}")
        self.out.write(_disk_line(self.system))

"""Driving adapter and composition root: the only place that wires concrete classes."""

import argparse
import sys

from .adapters.system import DryRunSystem, LocalSystem
from .adapters.ui import AutoYesPrompt, ConsoleOutput, QuestionaryPrompt, SpinnerProgress
from .domain import Step
from .ports import SystemPort
from .services import CleanService, ReportService
from .steps import REGISTRY, CommandStep

DISKS = ["/", "/home"]


def _build_steps(args: argparse.Namespace, system: SystemPort) -> list[Step]:
    unknown = [n for n in args.steps if n not in REGISTRY]
    if unknown:
        sys.exit(f"unknown step(s): {', '.join(unknown)}. See `diskaudit list`.")
    # Destructive steps run only when named explicitly.
    names = args.steps or [n for n, c in REGISTRY.items() if not c.destructive]
    steps: list[Step] = [REGISTRY[n](system) for n in names]
    steps += [CommandStep(system, *spec) for spec in args.add or []]
    return steps


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diskaudit", description="Audit and clean disk usage.")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("steps", nargs="*", help="step names (default: all)")
    common.add_argument("--disk", action="append", help="mount to show usage for (default: / and /home)")
    common.add_argument(
        "--add", nargs=3, action="append", metavar=("NAME", "CHECK_CMD", "RUN_CMD"),
        help="ad-hoc step: CHECK_CMD lists items (exit 0 + output = applicable), RUN_CMD acts",
    )

    sub.add_parser("list", help="list predefined steps")

    r = sub.add_parser("report", parents=[common], help="check only, change nothing")
    r.add_argument("-v", "--verbose", action="store_true")

    c = sub.add_parser("clean", parents=[common], help="check, confirm, run")
    c.add_argument("-y", "--yes", action="store_true", help="skip confirmations")
    c.add_argument("-n", "--dry-run", action="store_true", help="print mutating commands, run nothing")
    return p


def main() -> None:
    args = _parser().parse_args()
    out = ConsoleOutput()

    if args.cmd == "list":
        for name, cls in REGISTRY.items():
            out.write(f"{name:16} {cls.description}")
        return

    if args.cmd == "report":
        system = LocalSystem()
        ReportService(system, out, SpinnerProgress(), args.disk or DISKS).execute(_build_steps(args, system), args.verbose)
        return

    system = DryRunSystem() if args.dry_run else LocalSystem()
    prompt = AutoYesPrompt() if args.yes else QuestionaryPrompt()
    CleanService(system, out, prompt, SpinnerProgress(), args.disk or DISKS).execute(_build_steps(args, system))

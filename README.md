# diskaudit

Audit and clean disk usage on Arch Linux. Every step checks first, then asks before acting.

## Install

```
uv sync
```

## Usage

```
uv run diskaudit list                      # predefined steps
uv run diskaudit report -v                 # check only, changes nothing
uv run diskaudit clean [steps...]          # check, confirm, run
uv run diskaudit clean -n                  # dry run
uv run diskaudit clean -y                  # skip confirmations
uv run diskaudit report --add NAME "CHECK" "RUN"   # ad-hoc step
```

Steps: `pacman-cache`, `journal`, `kernel-modules`, `dkms`, `pacman-orphans`, `flatpak`.

## Extend

Subclass `Step` in `src/diskaudit/steps.py` and decorate it with `@register`. Implement `check()` and `run()`.

## Layout

Hexagonal: `domain`, `ports`, `steps` and `services` know nothing about subprocess or the prompt library. `adapters/` implements the ports and `cli.py` wires everything.

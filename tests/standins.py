"""Stand-ins for the programs the scripts call (grok, uv, uvx), and the bare environment the
scripts are run in. A stand-in is Python behind a launcher of the system's own kind, so that it
is found on the PATH and run on Windows as well as on macOS and Linux."""

from __future__ import annotations

import os
import sys
from pathlib import Path

POSIX = os.name == "posix"


def bare_environment(home: Path | None = None) -> dict:
    """As little as a process needs: nothing of the developer's on the PATH, and as the home
    folder the one given, or none that exists."""
    if POSIX:
        return {"PATH": "/usr/bin:/bin", "HOME": str(home or "/nonexistent")}
    windows = os.environ.get("SYSTEMROOT", r"C:\Windows")
    environment = {"PATH": windows + r"\System32", "SYSTEMROOT": windows, "COMSPEC": windows + r"\System32\cmd.exe"}
    if home:
        environment["USERPROFILE"] = str(home)
    return environment


def standin(folder: Path, name: str, source: str) -> None:
    """Puts a command called `name` in `folder` that runs the Python `source`."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / f"standin_{name}.py"
    script.write_text(source)
    if POSIX:
        launcher = folder / name
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        launcher.chmod(0o755)
    else:
        (folder / f"{name}.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n')

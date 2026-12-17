#!/usr/bin/env python3
"""Adds the OCI Generative AI models of config/oci-models.toml to Grok Build's configuration.

    python3 scripts/oci_models.py add    [--region us-chicago-1] [--config PATH] [--no-verify]
    python3 scripts/oci_models.py remove [--config PATH] [--no-verify]
    python3 scripts/oci_models.py show   [--region us-chicago-1]

Grok Build rewrites its configuration file when it changes a setting, and drops the comments
when it does. So this script does not mark its part of the file with comments: it owns the
tables it can recognise by their names and content, and replaces them as a whole.

It owns `[model_providers.oci]` and every `[model.<name>]` table that says
`model_provider = "oci"`. Everything else in the file is left as it is; only blank lines at
the end of the file may change.

The file is written in one step (a temporary file, then a rename), the previous content is
kept next to it as `config.toml.bak`, and when `grok` is installed the script asks it to load
the new file and puts the previous one back if it cannot.

Only the standard library, and Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

try:  # Python 3.11 and later
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - depends on the interpreter
    tomllib = None

CATALOG = Path(__file__).resolve().parent.parent / "config" / "oci-models.toml"
PROVIDER = "oci"
DEFAULT_REGION = "us-chicago-1"

# us-chicago-1, eu-frankfurt-1, ap-sydney-1, us-gov-ashburn-1
REGION = re.compile(r"[a-z]{2,}(-[a-z]+)+-[0-9]+")
ENDPOINT_REGION = re.compile(r"(inference\.generativeai\.)[a-z0-9-]+(\.oci\.)")
# A table header on its own line: [a.b] or [[a.b]], with an optional comment after it.
HEADER = re.compile(r"^[ \t]*(\[\[?)[ \t]*([^\[\]]+?)[ \t]*\]\]?[ \t]*(#.*)?\r?\n?$")
KEY_PART = re.compile(r"""[ \t]*(?:"((?:[^"\\]|\\.)*)"|'([^']*)'|([A-Za-z0-9_-]+))[ \t]*(\.|$)""")
USES_PROVIDER = re.compile(rf"""^[ \t]*model_provider[ \t]*=[ \t]*(["']){re.escape(PROVIDER)}\1""")


class ConfigError(Exception):
    """The configuration cannot be changed safely; the message says why."""


@dataclass
class Table:
    """A table header and the lines that follow it, up to the next header."""

    path: tuple[str, ...]
    lines: list[str] = field(default_factory=list)


def key_path(dotted: str) -> tuple[str, ...]:
    """The parts of a dotted TOML key: `model."oci-gpt-4-1"` is ("model", "oci-gpt-4-1")."""
    parts = []
    position = 0
    more = True  # a key has at least one part, and a dot is followed by another
    while more:
        match = KEY_PART.match(dotted, position)
        if not match:
            return ()
        parts.append(next(group for group in match.groups()[:3] if group is not None))
        position = match.end()
        more = match.group(4) == "."
    return tuple(parts) if position == len(dotted) else ()


def split_tables(text: str) -> tuple[list[str], list[Table]]:
    """The lines before the first table header, and the tables in the order they appear."""
    preamble: list[str] = []
    tables: list[Table] = []
    for line in text.splitlines(keepends=True):
        header = HEADER.match(line)
        if header:
            tables.append(Table(path=key_path(header.group(2)), lines=[line]))
        elif tables:
            tables[-1].lines.append(line)
        else:
            preamble.append(line)
    return preamble, tables


def line_ending(text: str) -> str:
    """The line ending the file uses: Windows' when it has one, Unix's otherwise."""
    return "\r\n" if "\r\n" in text else "\n"


def owned_models(tables: list[Table]) -> set[str]:
    """The names of the model tables that use the OCI provider."""
    return {
        table.path[1]
        for table in tables
        if len(table.path) == 2 and table.path[0] == "model" and any(USES_PROVIDER.match(line) for line in table.lines[1:])
    }


def is_owned(table: Table, models: set[str]) -> bool:
    path = table.path
    if path[:2] == ("model_providers", PROVIDER):
        return True
    return len(path) >= 2 and path[0] == "model" and path[1] in models


def strip_owned(text: str) -> str:
    """The configuration without the tables this script owns; the rest is unchanged."""
    preamble, tables = split_tables(text)
    models = owned_models(tables)
    kept = [table for table in tables if not is_owned(table, models)]
    if len(kept) == len(tables):
        return text
    result = "".join(preamble) + "".join("".join(table.lines) for table in kept)
    # A removed table takes the blank lines after it along; only the end of the file is tidied.
    return result.rstrip("\r\n") + line_ending(text) if result.strip() else ""


def catalog_models(catalog: Path = CATALOG) -> list[str]:
    """The model names of the catalogue, in its order."""
    _, tables = split_tables(catalog.read_text(encoding="utf-8"))
    return [table.path[1] for table in tables if len(table.path) == 2 and table.path[0] == "model"]


def render_block(region: str = DEFAULT_REGION, catalog: Path = CATALOG) -> str:
    """The tables to add, for a region: the catalogue without its comments."""
    if not REGION.fullmatch(region):
        raise ConfigError(f"not an OCI region name: {region!r} (expected something like {DEFAULT_REGION})")
    lines = [line for line in catalog.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")]
    block = "\n".join(lines).strip("\n") + "\n"
    block, replaced = ENDPOINT_REGION.subn(lambda match: match.group(1) + region + match.group(2), block)
    if replaced != 1:
        raise ConfigError(f"{catalog} must name the OCI Generative AI endpoint exactly once, found {replaced}")
    return block


def merge(existing: str, block: str) -> str:
    """The configuration with the block in place of whatever this script owned before.

    The block goes where the first owned table was, and at the end when there was none. Keeping
    its place means that tables Grok Build appended after it stay after it, and that adding the
    same block again changes nothing.
    """
    preamble, tables = split_tables(existing)
    models = owned_models(tables)
    first = next((index for index, table in enumerate(tables) if is_owned(table, models)), len(tables))
    before = "".join(preamble) + "".join("".join(table.lines) for table in tables[:first])
    after = "".join("".join(table.lines) for table in tables[first:] if not is_owned(table, models))

    ending = line_ending(existing)
    result = before.rstrip("\r\n") + ending * 2 if before.strip() else ""
    result += block.replace("\n", ending)
    if after.strip():
        result += ending + after
    return result


def check_toml(text: str, what: str) -> None:
    """Raises when the text is not valid TOML. Without tomllib (Python 3.9, 3.10) it checks nothing."""
    if tomllib is None:
        return
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{what} is not valid TOML: {error}") from error


def default_config() -> Path:
    """Grok Build's own file: config.toml in $GROK_HOME, or in .grok of the home folder."""
    home = os.environ.get("GROK_HOME")
    if home:
        return Path(home) / "config.toml"
    try:
        return Path.home() / ".grok" / "config.toml"
    except RuntimeError as error:  # no HOME, or on Windows no USERPROFILE
        raise ConfigError("cannot tell where your home folder is: name the file with --config") from error


def chosen_config(arguments: argparse.Namespace) -> Path:
    return Path(arguments.config) if arguments.config else default_config()


def is_groks_own(config: Path) -> bool:
    try:
        return config == Path(os.path.realpath(default_config()))
    except ConfigError:
        return False


def read(config: Path) -> str:
    if not config.exists():
        return ""
    # newline="" keeps the file's own line endings, so the lines we do not own stay as they are.
    try:
        with open(config, encoding="utf-8", newline="") as file:
            return file.read()
    except UnicodeDecodeError as error:
        raise ConfigError(f"{config} is not UTF-8 text, which TOML requires: {error}") from error


def write(config: Path, text: str) -> None:
    """Replaces the file in one step, keeping its permissions. A new file is private to its owner."""
    config.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(config.stat().st_mode) if config.exists() else 0o600
    handle, temporary = tempfile.mkstemp(dir=str(config.parent), prefix=config.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, config)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def grok_loads(expected: list[str]) -> tuple[bool, str]:
    """Whether `grok models` runs, and lists the expected models. The second value is its output."""
    # The full path, because on Windows a program is found by its extension (grok.exe, grok.cmd).
    grok = shutil.which("grok") or "grok"
    try:
        done = subprocess.run([grok, "models"], check=False, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    output = done.stdout + done.stderr
    missing = [name for name in expected if name not in output]
    return done.returncode == 0 and not missing, output


def apply(config: Path, new: str, expected: list[str], verify: bool) -> str:
    """Writes the new content, checks that Grok Build loads it, and says what happened."""
    # A symbolic link (a dotfiles folder) is followed, so the link itself is not replaced by a file.
    config = Path(os.path.realpath(config))
    old = read(config)
    check_toml(old, f"{config} as it is now")
    if new == old:
        return "nothing to change"
    check_toml(new, "the result")

    # Verification needs grok, and only means something when grok reads this very file.
    verify = verify and shutil.which("grok") is not None and is_groks_own(config)
    # When grok does not run before the change either, there is nothing to compare the result with.
    comparable = verify and grok_loads([])[0]

    existed = config.exists()
    if existed:
        shutil.copy2(config, config.with_name(config.name + ".bak"))
    write(config, new)

    if verify and not comparable:
        return "written; not checked with grok, which did not run before the change either"
    if verify:
        loaded, output = grok_loads(expected)
        if not loaded:
            if existed:
                write(config, old)
            else:
                config.unlink()
            raise ConfigError(f"Grok Build did not load the new configuration, so {config} was put back as it was.\n{output.strip()}")
        return "written, and Grok Build loads it"
    return "written"


def command_add(arguments: argparse.Namespace) -> int:
    block = render_block(arguments.region)
    config = chosen_config(arguments)
    outcome = apply(config, merge(read(config), block), catalog_models(), arguments.verify)
    print(f"OCI models ({arguments.region}) in {config}: {outcome}.")
    print("Set OCI_GENAI_API_KEY to an OCI Generative AI API key of that region, then run: grok models")
    return 0


def command_remove(arguments: argparse.Namespace) -> int:
    config = chosen_config(arguments)
    if not config.exists():
        print(f"{config} does not exist: nothing to remove.")
        return 0
    outcome = apply(config, strip_owned(read(config)), [], arguments.verify)
    print(f"OCI models removed from {config}: {outcome}.")
    return 0


def command_show(arguments: argparse.Namespace) -> int:
    sys.stdout.write(render_block(arguments.region))
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(description="Add OCI Generative AI models to Grok Build's configuration.")
    commands = top.add_subparsers(dest="command", required=True)

    def region(command: argparse.ArgumentParser) -> None:
        command.add_argument("--region", default=DEFAULT_REGION, help="the OCI region of your API key (default: %(default)s)")

    def config(command: argparse.ArgumentParser) -> None:
        command.add_argument("--config", help="Grok Build's configuration file (default: config.toml in $GROK_HOME, or in ~/.grok)")
        command.add_argument("--no-verify", dest="verify", action="store_false", help="do not ask grok to load the result")

    add = commands.add_parser("add", help="add the models, or replace the ones added before")
    region(add)
    config(add)
    add.set_defaults(run=command_add)

    remove = commands.add_parser("remove", help="take the models out again")
    config(remove)
    remove.set_defaults(run=command_remove)

    show = commands.add_parser("show", help="print the tables, to paste them by hand")
    region(show)
    show.set_defaults(run=command_show)
    return top


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        return arguments.run(arguments)
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

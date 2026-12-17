#!/usr/bin/env python3
"""Adds the OCI Generative AI models of config/oci-models.toml to Grok Build's configuration.

    python3 scripts/oci_models.py add    [--region us-chicago-1] [--dedicated NAME=ENDPOINT_OCID]
                                         [--config PATH] [--no-verify]
    python3 scripts/oci_models.py remove [--dedicated NAME] [--config PATH] [--no-verify]
    python3 scripts/oci_models.py show   [--region us-chicago-1] [--dedicated NAME=ENDPOINT_OCID]

`--dedicated` adds a model of your own that is served by an endpoint of a dedicated AI cluster,
under the name you give it. `add` keeps the dedicated models added before.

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
# A model on a dedicated AI cluster is addressed by the identifier of its endpoint. With an API
# key the OCI endpoint serves it on chat_completions; `responses` answers 404.
DEDICATED_BACKEND = "chat_completions"
DEFAULT_CONTEXT_WINDOW = 128000

# us-chicago-1, eu-frankfurt-1, ap-sydney-1, us-gov-ashburn-1
REGION = re.compile(r"[a-z]{2,}(-[a-z]+)+-[0-9]+")
ENDPOINT_REGION = re.compile(r"(inference\.generativeai\.)[a-z0-9-]+(\.oci\.)")
# A table header on its own line: [a.b] or [[a.b]], with an optional comment after it.
HEADER = re.compile(r"^[ \t]*(\[\[?)[ \t]*([^\[\]]+?)[ \t]*\]\]?[ \t]*(#.*)?\r?\n?$")
KEY_PART = re.compile(r"""[ \t]*(?:"((?:[^"\\]|\\.)*)"|'([^']*)'|([A-Za-z0-9_-]+))[ \t]*(\.|$)""")
# ocid1.generativeaiendpoint.<realm>.<region>.<unique part>
ENDPOINT_OCID = re.compile(r"ocid1\.generativeaiendpoint\.[a-z0-9]+\.(?P<region>[a-z0-9-]+)\.[a-z0-9]+")
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
MODEL_VALUE = re.compile(r"""^[ \t]*model[ \t]*=[ \t]*(["'])(?P<value>[^"']*)\1""")
USES_PROVIDER = re.compile(rf"""^[ \t]*model_provider[ \t]*=[ \t]*(["']){re.escape(PROVIDER)}\1""")


class ConfigError(Exception):
    """The configuration cannot be changed safely; the message says why."""


@dataclass
class Table:
    """A table header and the lines that follow it, up to the next header."""

    path: tuple[str, ...]
    lines: list[str] = field(default_factory=list)


def key_path(dotted: str) -> tuple[str, ...]:
    """The parts of a dotted TOML key: `model."oci-gpt-oss-120b"` is ("model", "oci-gpt-oss-120b")."""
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


def dedicated_models(text: str) -> dict[str, tuple[str, str]]:
    """The dedicated models in a configuration, in its order: name -> (endpoint, the tables as text).

    A dedicated model is a model table of the OCI provider whose `model` is the identifier of an
    endpoint. Its text is kept as it is, so that what Grok Build or a person changed in it
    (a longer context window, a display name) survives the next `add`.
    """
    _, tables = split_tables(text)
    found: dict[str, tuple[str, str]] = {}
    for name in owned_models(tables):
        own = [table for table in tables if table.path[:2] == ("model", name)]
        values = [MODEL_VALUE.match(line) for table in own if len(table.path) == 2 for line in table.lines[1:]]
        endpoint = next((match.group("value") for match in values if match and ENDPOINT_OCID.fullmatch(match.group("value"))), None)
        if endpoint:
            lines = "".join("".join(table.lines) for table in own).replace("\r\n", "\n")
            found[name] = (endpoint, lines.strip("\n") + "\n")
    # In the order of the file, which a set does not keep.
    order = [table.path[1] for table in tables if len(table.path) == 2 and table.path[0] == "model"]
    return {name: found[name] for name in order if name in found}


def endpoint_region(endpoint: str) -> str:
    match = ENDPOINT_OCID.fullmatch(endpoint)
    if not match:
        raise ConfigError(
            f"not the identifier of a Generative AI endpoint: {endpoint!r} (expected ocid1.generativeaiendpoint.oc1.<region>.<unique part>)"
        )
    return match.group("region")


def parse_dedicated(values: list[str], region: str, context_window: int, existing: str = "") -> dict[str, str]:
    """The tables for `--dedicated NAME=ENDPOINT_OCID`, by name. Raises when one cannot work."""
    if context_window < 1:
        raise ConfigError(f"not a context window: {context_window}")
    catalogue = set(catalog_models())
    _, tables = split_tables(existing)
    owned = owned_models(tables)
    by_hand = {table.path[1] for table in tables if len(table.path) >= 2 and table.path[0] == "model"} - owned
    rendered: dict[str, str] = {}
    for value in values:
        name, separator, endpoint = value.partition("=")
        name, endpoint = name.strip(), endpoint.strip()
        if not separator or not MODEL_NAME.fullmatch(name):
            raise ConfigError(f"--dedicated takes NAME=ENDPOINT_OCID, with a name of letters, digits, - and _: got {value!r}")
        if name in catalogue:
            raise ConfigError(f"{name} is a model of the catalogue: give the dedicated model another name")
        if name in by_hand:
            raise ConfigError(
                f"[model.{name}] is already in the configuration and is not one of ours: give the dedicated model another name"
            )
        if name in rendered:
            raise ConfigError(f"--dedicated names {name} twice")
        found = endpoint_region(endpoint)
        if found != region:
            raise ConfigError(
                f"the endpoint of {name} is in {found}, and the models are being added for {region}. "
                f"The endpoint, the on-demand models and the API key share one region: pass --region {found}"
            )
        rendered[name] = (
            f"[model.{name}]\n"
            f'model = "{endpoint}"\n'
            f'model_provider = "{PROVIDER}"\n'
            f'name = "{name} (OCI dedicated)"\n'
            f'api_backend = "{DEDICATED_BACKEND}"\n'
            f"context_window = {context_window}\n"
        )
    return rendered


def with_dedicated(block: str, dedicated: dict[str, str]) -> str:
    """The catalogue's tables followed by the dedicated models, a blank line between tables."""
    return block + "".join("\n" + text for text in dedicated.values())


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
    region = arguments.region
    block = render_block(region)
    config = chosen_config(arguments)
    existing = read(config)
    new = parse_dedicated(arguments.dedicated, region, arguments.dedicated_context_window, existing)

    # The dedicated models added before stay. One whose endpoint is in another region than the
    # one being written cannot work any more (one provider, one base_url), and is the user's to
    # take out: nothing of theirs is dropped without being asked for.
    before = dedicated_models(existing)
    elsewhere = [name for name, (endpoint, _) in before.items() if name not in new and endpoint_region(endpoint) != region]
    if elsewhere:
        names = ", ".join(elsewhere)
        raise ConfigError(
            f"{names}: the endpoint is in another region than {region}, and the models share one region. "
            f"Keep the region, or take it out first: remove {' '.join('--dedicated ' + name for name in elsewhere)}"
        )
    dedicated = {**{name: text for name, (_, text) in before.items()}, **new}

    expected = catalog_models() + list(dedicated)
    outcome = apply(config, merge(existing, with_dedicated(block, dedicated)), expected, arguments.verify)
    print(f"OCI models ({region}) in {config}: {outcome}.")
    if dedicated:
        print(f"Dedicated endpoints: {', '.join(dedicated)}.")
    print("Set OCI_GENAI_API_KEY to an OCI Generative AI API key of that region, then run: grok models")
    return 0


def command_remove(arguments: argparse.Namespace) -> int:
    config = chosen_config(arguments)
    if not config.exists():
        print(f"{config} does not exist: nothing to remove.")
        return 0
    existing = read(config)
    if not arguments.dedicated:
        outcome = apply(config, strip_owned(existing), [], arguments.verify)
        print(f"OCI models removed from {config}: {outcome}.")
        return 0

    before = dedicated_models(existing)
    unknown = [name for name in arguments.dedicated if name not in before]
    if unknown:
        there = ", ".join(before) or "none"
        raise ConfigError(f"no dedicated model named {', '.join(unknown)} in {config} (the ones there: {there})")
    preamble, tables = split_tables(existing)
    named = set(arguments.dedicated)
    kept = [table for table in tables if not (len(table.path) >= 2 and table.path[0] == "model" and table.path[1] in named)]
    result = "".join(preamble) + "".join("".join(table.lines) for table in kept)
    result = result.rstrip("\r\n") + line_ending(existing) if result.strip() else ""
    remaining = [name for name in catalog_models() + list(before) if name not in arguments.dedicated]
    outcome = apply(config, result, remaining, arguments.verify)
    print(f"{', '.join(arguments.dedicated)} removed from {config}: {outcome}.")
    return 0


def command_show(arguments: argparse.Namespace) -> int:
    new = parse_dedicated(arguments.dedicated, arguments.region, arguments.dedicated_context_window)
    sys.stdout.write(with_dedicated(render_block(arguments.region), new))
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(description="Add OCI Generative AI models to Grok Build's configuration.")
    commands = top.add_subparsers(dest="command", required=True)

    def region(command: argparse.ArgumentParser) -> None:
        command.add_argument("--region", default=DEFAULT_REGION, help="the OCI region of your API key (default: %(default)s)")

    def dedicated(command: argparse.ArgumentParser) -> None:
        command.add_argument(
            "--dedicated",
            action="append",
            default=[],
            metavar="NAME=ENDPOINT_OCID",
            help="also add a model served by an endpoint of a dedicated AI cluster, under this name; may be given more than once",
        )
        command.add_argument(
            "--dedicated-context-window",
            type=int,
            default=DEFAULT_CONTEXT_WINDOW,
            metavar="TOKENS",
            help="the context window of the models named with --dedicated (default: %(default)s)",
        )

    def config(command: argparse.ArgumentParser) -> None:
        command.add_argument("--config", help="Grok Build's configuration file (default: config.toml in $GROK_HOME, or in ~/.grok)")
        command.add_argument("--no-verify", dest="verify", action="store_false", help="do not ask grok to load the result")

    add = commands.add_parser("add", help="add the models, or replace the ones added before")
    region(add)
    dedicated(add)
    config(add)
    add.set_defaults(run=command_add)

    remove = commands.add_parser("remove", help="take the models out again")
    remove.add_argument(
        "--dedicated", action="append", default=[], metavar="NAME", help="take out only this dedicated model; may be given more than once"
    )
    config(remove)
    remove.set_defaults(run=command_remove)

    show = commands.add_parser("show", help="print the tables, to paste them by hand")
    region(show)
    dedicated(show)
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

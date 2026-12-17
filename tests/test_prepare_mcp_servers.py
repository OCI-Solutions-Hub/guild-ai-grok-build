"""scripts/prepare_mcp_servers.py with stand-ins for uv and uvx: what it downloads, the folder it
makes and the sandbox profile it prints. The real downloads are in tests/integration."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from .standins import POSIX, bare_environment, standin

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "prepare_mcp_servers.py"

# Answers `uv cache dir` and `uv tool dir` with the folders named in the environment.
UV = """\
import os, sys
print(os.environ["STANDIN_" + sys.argv[1].upper()])
"""
# Writes down how it was called, and ends the way the environment says.
UVX = """\
import json, os, sys
with open(os.environ["STANDIN_CALLS"], "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("STANDIN_UVX_ENDS", "0")))
"""


@pytest.fixture
def machine(tmp_path) -> dict:
    """A home folder, and uv and uvx on the PATH."""
    binaries, home = tmp_path / "bin", tmp_path / "home"
    home.mkdir()
    standin(binaries, "uv", UV)
    standin(binaries, "uvx", UVX)
    environment = bare_environment(home)
    environment.update(
        PATH=os.pathsep.join([str(binaries), environment["PATH"]]),
        STANDIN_CACHE=str(tmp_path / "uv cache"),
        STANDIN_TOOL=str(tmp_path / "uv" / "tools"),
        STANDIN_CALLS=str(tmp_path / "calls"),
    )
    return environment


def prepare(environment: dict, command: list[str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(command or [sys.executable, str(SCRIPT)], check=False, capture_output=True, text=True, env=environment)


def calls(environment: dict) -> list[list[str]]:
    written = Path(environment["STANDIN_CALLS"])
    return [json.loads(line) for line in written.read_text().splitlines()] if written.exists() else []


def home_of(environment: dict) -> Path:
    return Path(environment["HOME" if POSIX else "USERPROFILE"])


def test_it_downloads_every_server_of_the_plugin_at_its_pinned_version_and_runs_none(machine):
    done = prepare(machine)
    assert done.returncode == 0, done.stderr
    servers = json.loads((REPO / ".mcp.json").read_text())["mcpServers"]
    assert calls(machine) == [["--from", server["args"][0], "python", "-c", "pass"] for server in servers.values()]
    assert all("@" in call[1] for call in calls(machine))


def test_it_makes_the_audit_folder_private(machine):
    done = prepare(machine)
    assert done.returncode == 0, done.stderr
    audit = home_of(machine) / ".oci-api-mcp-server"
    assert audit.is_dir()
    if POSIX:
        assert stat.S_IMODE(audit.stat().st_mode) == 0o700


def test_a_folder_that_others_could_read_is_made_private(machine):
    audit = home_of(machine) / ".oci-api-mcp-server"
    audit.mkdir(mode=0o755)
    assert prepare(machine).returncode == 0
    if POSIX:
        assert stat.S_IMODE(audit.stat().st_mode) == 0o700


def test_the_audit_folder_can_be_named(machine, tmp_path):
    machine["OCI_API_MCP_AUDIT_LOG_DIR"] = str(tmp_path / "elsewhere" / "audit")
    done = prepare(machine)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "elsewhere" / "audit").is_dir()
    assert not (home_of(machine) / ".oci-api-mcp-server").exists()


def test_the_profile_it_prints_is_toml_that_names_the_three_folders(machine):
    """Pasted into ~/.grok/sandbox.toml as printed, so it has to parse: a Windows path has
    backslashes, and one folder here has a space."""
    done = prepare(machine)
    profile = tomllib.loads("[profiles.oci]" + done.stdout.split("[profiles.oci]", 1)[1])["profiles"]["oci"]
    assert profile == {
        "extends": "workspace",
        "read_write": [machine["STANDIN_CACHE"], machine["STANDIN_TOOL"], str(home_of(machine) / ".oci-api-mcp-server")],
    }


def test_without_uv_it_says_what_to_install_and_does_nothing(machine):
    machine["PATH"] = bare_environment()["PATH"]
    done = prepare(machine)
    assert done.returncode == 2
    assert "install uv" in done.stderr
    assert not (home_of(machine) / ".oci-api-mcp-server").exists()


def test_a_download_that_fails_stops_it_before_it_claims_to_be_done(machine):
    machine["STANDIN_UVX_ENDS"] = "3"
    done = prepare(machine)
    assert done.returncode == 3
    assert len(calls(machine)) == 1
    assert "Done." not in done.stdout and "[profiles.oci]" not in done.stdout


@pytest.mark.skipif(not POSIX, reason="the shell script is the short name on macOS and Linux")
def test_the_shell_script_is_the_same_thing(machine):
    done = prepare(machine, [str(REPO / "scripts" / "prepare-mcp-servers.sh")])
    assert done.returncode == 0, done.stderr
    assert len(calls(machine)) == 2 and "[profiles.oci]" in done.stdout

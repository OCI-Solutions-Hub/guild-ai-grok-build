"""What the integration tests share. They drive the real `grok` command against OCI Generative
AI, in a home folder made for the run, so nothing of the developer's own Grok Build, Claude or
Cursor settings is read and nothing of theirs is changed.

They run when `grok` is installed. The tests in which a model works also need
OCI_GENAI_API_KEY and are skipped without it; the others (the installer with grok checking its
work, the plugin's manifest, skills and MCP servers) need no key and no sign-in:

    OCI_GENAI_API_KEY=... make integration

    OCI_GENAI_REGION          the region of the key (default us-chicago-1)
    GROK_BIN                  the grok command to test (default: the one on the PATH)
    GROK_BUILD_TEST_MODEL     the catalogue model that drives the plugin tests (default oci-grok-4-20)
    GROK_BUILD_TEST_OCI_PROFILE  an OCI CLI profile with a valid session or key: also run the
                              one test that calls OCI with it (a read-only `iam region list`)
    GROK_BUILD_TEST_DEDICATED_ENDPOINT  the OCID of an endpoint of a dedicated AI cluster, in the
                              region and tenancy of the key: also run the coding task on it
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
SCRIPTS = REPO / "scripts"


def pytest_collection_modifyitems(items):
    for item in items:
        if Path(str(item.fspath)).parent == Path(__file__).parent:
            item.add_marker(pytest.mark.integration)


def clean_environment(home: Path, *folders: str) -> dict:
    """An environment with `home` as the home folder and nothing of the developer's own, on the
    PATH the given folders and the system's."""
    if os.name != "nt":
        return {"HOME": str(home), "PATH": os.pathsep.join([*folders, "/usr/bin", "/bin", "/usr/sbin", "/sbin"]), "TERM": "xterm-256color"}
    windows = os.environ.get("SYSTEMROOT", r"C:\Windows")
    roaming, local = home / "AppData" / "Roaming", home / "AppData" / "Local"
    for folder in (roaming, local / "Temp"):
        folder.mkdir(parents=True, exist_ok=True)
    return {
        "USERPROFILE": str(home),
        "HOME": str(home),
        "APPDATA": str(roaming),
        "LOCALAPPDATA": str(local),
        "TEMP": str(local / "Temp"),
        "TMP": str(local / "Temp"),
        "SYSTEMROOT": windows,
        "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE", "C:"),
        "COMSPEC": os.environ.get("COMSPEC", windows + r"\System32\cmd.exe"),
        "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
        "PATH": os.pathsep.join([*folders, windows + r"\System32", windows]),
    }


@dataclass
class Run:
    """One finished `grok` command."""

    returncode: int
    stdout: str
    stderr: str

    def json(self) -> dict:
        try:
            return json.loads(self.stdout)
        except ValueError:
            pytest.fail(f"grok did not print JSON (exit {self.returncode}).\nstdout: {self.stdout[:2000]}\nstderr: {self.stderr[-2000:]}")

    def events(self) -> list[dict]:
        """The events of `--output-format streaming-json`."""
        events = []
        for line in self.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        return events

    def text(self) -> str:
        return "".join(event.get("data", "") for event in self.events() if event.get("type") == "text")

    def tool_results(self) -> list[dict]:
        """The raw output of every tool call that completed."""
        return [
            event["rawOutput"]
            for event in self.events()
            if event.get("type") == "tool_call_update" and event.get("status") == "completed" and isinstance(event.get("rawOutput"), dict)
        ]

    def tool_inputs(self) -> list[dict]:
        return [event.get("rawInput") or {} for event in self.events() if event.get("type") == "tool_call"]

    def mcp_results(self, server: str, tool: str) -> list[str]:
        """What an MCP tool answered, each time it was called and answered without an error."""
        return [
            result["output"]["OkayOutput"]
            for result in self.tool_results()
            if result.get("type") == "MCP"
            and result.get("server_name") == server
            and result.get("tool_name") == tool
            and "OkayOutput" in result.get("output", {})
        ]

    def began_before_the_servers_connected(self) -> bool:
        """Grok Build does not hold the first turn until every MCP server has connected. A model
        asked in that moment is told not to use the server's tools yet and to say that it "is
        still connecting": an answer with those words and no MCP call (docs/plugin.md)."""
        called = any(result.get("type") == "MCP" for result in self.tool_results())
        return not called and "connecting" in self.text().lower()

    def describe(self) -> str:
        return f"exit {self.returncode}\nanswer: {self.text()[:1500]}\ntool calls: {json.dumps(self.tool_inputs())[:1500]}\nstderr: {self.stderr[-1500:]}"


@dataclass
class Grok:
    """The grok command, with a home folder of its own and a clean environment."""

    binary: str
    home: Path
    key: str = field(repr=False)  # pytest prints a fixture's repr when a test fails: never the key
    extra_env: dict = field(repr=False)
    sandboxed: bool = True

    def environment(self) -> dict:
        path = [str(Path(self.binary).parent)]
        uvx = shutil.which("uvx")
        if uvx:
            path.append(str(Path(uvx).parent))
        environment = clean_environment(self.home, *path, str(Path(sys.executable).parent))
        if self.key:
            environment["OCI_GENAI_API_KEY"] = self.key
        environment.update(self.extra_env)
        return environment

    def __call__(self, *arguments: str, cwd: Path | None = None, timeout: int = 300) -> Run:
        try:
            done = subprocess.run(
                [self.binary, *arguments],
                check=False,
                capture_output=True,
                text=True,
                cwd=cwd or self.home,
                env=self.environment(),
                stdin=subprocess.DEVNULL,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as expired:
            pytest.fail(
                f"grok {' '.join(arguments)[:200]} did not finish within {timeout} seconds.\n"
                f"stdout ends: {(expired.stdout or b'')[-1500:]!r}\nstderr ends: {(expired.stderr or b'')[-1500:]!r}"
            )
        return Run(done.returncode, done.stdout, done.stderr)

    def ask(self, prompt: str, model: str, cwd: Path, *, sandbox: str = "workspace", stream: bool = False, turns: int = 10) -> Run:
        """One prompt without a person present: every tool call is approved, inside a sandbox
        where this machine can start one (see `sandbox_starts`)."""
        if not self.key:
            pytest.skip("OCI_GENAI_API_KEY is not set: no model to ask")
        cwd.mkdir(parents=True, exist_ok=True)
        output = "streaming-json" if stream else "json"
        inside = ["--sandbox", sandbox] if self.sandboxed else []
        return self("-p", prompt, "-m", model, "--yolo", *inside, "--max-turns", str(turns), "--output-format", output, cwd=cwd)


def sandbox_starts() -> tuple[bool, str]:
    """Whether Grok Build's sandbox can start here, and why not.

    On Linux the sandbox is bubblewrap, and Ubuntu 23.10 and later refuse it an unprivileged user
    namespace until an administrator allows that; every `grok --sandbox` then ends at once with
    "bwrap: setting up uid map: Permission denied". The suite runs without the sandbox on such a
    machine and says so, because nothing here can change it. GROK_BUILD_TEST_SANDBOX=on or off
    overrides what is found."""
    setting = os.environ.get("GROK_BUILD_TEST_SANDBOX", "").lower()
    if setting in ("on", "off"):
        return setting == "on", f"GROK_BUILD_TEST_SANDBOX={setting}"
    if not sys.platform.startswith("linux"):
        return True, ""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False, "bwrap is not installed"
    tried = subprocess.run([bwrap, "--ro-bind", "/", "/", "true"], check=False, capture_output=True, text=True)
    return tried.returncode == 0, tried.stderr.strip()


SANDBOXED, WHY_NOT = sandbox_starts()


def pytest_report_header() -> str:
    return "Grok Build sandbox: " + ("used" if SANDBOXED else f"not used ({WHY_NOT})")


@pytest.fixture(scope="session")
def grok_binary() -> str:
    binary = os.environ.get("GROK_BIN") or shutil.which("grok")
    if not binary:
        pytest.skip("grok is not installed (https://x.ai/cli), and GROK_BIN is not set")
    return binary


@pytest.fixture(scope="session")
def key() -> str:
    value = os.environ.get("OCI_GENAI_API_KEY")
    if not value:
        pytest.skip("OCI_GENAI_API_KEY is not set")
    return value


@pytest.fixture(scope="session")
def region() -> str:
    return os.environ.get("OCI_GENAI_REGION", "us-chicago-1")


def ask_once_the_servers_have_connected(grok: Grok, prompt: str, model: str, cwd: Path, *, tries: int = 3, **options) -> Run:
    """`grok.ask` for a prompt that needs the plugin's MCP servers. A turn that began before the
    servers had connected says nothing about the model or the plugin, so the prompt is asked
    again, and the run's warnings count how often that happened."""
    for _ in range(tries):
        run = grok.ask(prompt, model, cwd, **options)
        if not run.began_before_the_servers_connected():
            break
        warnings.warn(f"Grok Build began a turn of {model} before the MCP servers had connected; asked again", stacklevel=2)
    return run


def new_home(folder: Path) -> Path:
    """A home folder whose Grok Build sends no telemetry and does not update itself mid-test."""
    (folder / ".grok").mkdir(parents=True)
    (folder / ".grok" / "config.toml").write_text("[cli]\nauto_update = false\n\n[features]\ntelemetry = false\n")
    return folder


def shared_uv_cache() -> dict:
    """The developer's own uv cache, so a run does not download the MCP servers again."""
    if not shutil.which("uv"):
        return {}
    cache = subprocess.run(["uv", "cache", "dir"], check=False, capture_output=True, text=True).stdout.strip()
    return {"UV_CACHE_DIR": cache} if cache else {}


@pytest.fixture(scope="session")
def grok(grok_binary, region, tmp_path_factory) -> Grok:
    """grok with the models of the catalogue, added the way the README says, and no xAI sign-in.
    With the key when there is one: what needs a model asks for it, the rest runs without."""
    home = new_home(tmp_path_factory.mktemp("home"))
    config = home / ".grok" / "config.toml"
    added = subprocess.run(
        [sys.executable, str(SCRIPTS / "oci_models.py"), "add", "--region", region, "--config", str(config), "--no-verify"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert added.returncode == 0, added.stderr
    return Grok(grok_binary, home, os.environ.get("OCI_GENAI_API_KEY", ""), shared_uv_cache(), SANDBOXED)


@pytest.fixture(scope="session")
def plugin_source(tmp_path_factory) -> Path:
    """The files git has or would add, copied out: the plugin as a clone of the repository gives it."""
    source = tmp_path_factory.mktemp("plugin") / "guild-ai-grok-build"
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], check=True, capture_output=True, text=True, cwd=REPO
    )
    for name in listed.stdout.splitlines():
        if (REPO / name).is_file():
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / name, source / name)
    return source


@pytest.fixture(scope="session")
def grok_with_plugin(grok, plugin_source) -> Grok:
    """grok with the plugin installed from the copy, and its MCP servers prepared as the README says."""
    if not shutil.which("uvx"):
        pytest.skip("uvx is not installed (https://docs.astral.sh/uv/): the plugin's MCP servers need it")
    prepared = subprocess.run(
        [sys.executable, str(plugin_source / "scripts" / "prepare_mcp_servers.py")],
        check=False,
        capture_output=True,
        text=True,
        env=grok.environment(),
    )
    assert prepared.returncode == 0, prepared.stderr
    profile = prepared.stdout.split("[profiles.oci]", 1)[1]
    (grok.home / ".grok" / "sandbox.toml").write_text("[profiles.oci]" + profile)
    installed = grok("plugin", "install", str(plugin_source), "--trust")
    assert installed.returncode == 0, installed.stderr + installed.stdout
    return grok


@pytest.fixture(scope="session")
def driver() -> str:
    """The catalogue model that drives the tests of the plugin."""
    return os.environ.get("GROK_BUILD_TEST_MODEL", "oci-grok-4-20")

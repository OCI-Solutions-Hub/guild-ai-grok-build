"""Unit tests of what the repository ships: the plugin manifest, the MCP servers, the skills,
the model catalogue and the documents that describe them. They keep the parts in agreement
with each other, and keep secrets and tenancy identifiers out of a repository meant to be read
by anyone. Nothing here needs grok, a network or a credential."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from scripts import oci_models

from .integration.conftest import Grok, Run

REPO = Path(__file__).resolve().parent.parent


def tracked_files() -> list[Path]:
    """The files git has or would add: tracked, and untracked but not ignored."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], check=True, capture_output=True, text=True, cwd=REPO
    )
    return [REPO / name for name in listed.stdout.splitlines() if (REPO / name).is_file()]


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# --- the plugin manifest -----------------------------------------------------------------------


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads(text_of(REPO / ".grok-plugin" / "plugin.json"))


def test_the_manifest_names_the_plugin(manifest):
    assert re.fullmatch(r"[a-z][a-z0-9-]*", manifest["name"])
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    assert 40 <= len(manifest["description"]) <= 300
    assert manifest["homepage"] == "https://github.com/OCI-Solutions-Hub/guild-ai-grok-build"


def test_the_manifest_and_the_project_have_the_same_version(manifest):
    project = tomllib.loads(text_of(REPO / "pyproject.toml"))["project"]
    assert manifest["version"] == project["version"]


def test_the_license_named_is_the_license_shipped(manifest):
    assert manifest["license"] == "UPL-1.0"
    assert "Universal Permissive License" in text_of(REPO / "LICENSE.txt")


# --- the MCP servers -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def servers() -> dict:
    return json.loads(text_of(REPO / ".mcp.json"))["mcpServers"]


def test_the_plugin_ships_the_two_oci_servers(servers):
    assert sorted(servers) == ["oci-pricing", "oci-sdk"]


def test_every_server_is_an_oracle_package_pinned_to_one_version(servers):
    """An unpinned package would let a new release change what runs on everyone's machine."""
    for name, server in servers.items():
        assert server["command"] == "uvx", name
        assert len(server["args"]) == 1, name
        assert re.fullmatch(r"oracle\.oci-[a-z-]+-mcp-server@\d+\.\d+\.\d+", server["args"][0]), server["args"][0]


def test_a_server_is_a_command_and_nothing_else(servers):
    """No `env` block: the servers read OCI_CONFIG_PROFILE and OCI_CLI_REGION from the environment
    they are started in (measured), and the terminal and the desktop app write a reference to a
    variable differently, so a block would work in one and not in the other.

    No start timeout: Grok Build 1.0.112 ignores one in a plugin's file (measured), so shipping
    it would only suggest a protection that is not there. scripts/prepare-mcp-servers.sh is the fix."""
    for name, server in servers.items():
        assert set(server) == {"command", "args"}, name


# --- the desktop app's manifest ----------------------------------------------------------------------

# The properties https://github.com/cursor/plugins/blob/main/schemas/plugin.schema.json allows;
# it refuses any other.
DESKTOP_PROPERTIES = {
    "name", "displayName", "description", "version", "minClientVersions", "author", "publisher", "homepage", "repository",
    "license", "logo", "keywords", "category", "tags", "commands", "agents", "skills", "rules", "hooks", "variables", "mcpServers",
}  # fmt: skip


@pytest.fixture(scope="module")
def desktop() -> dict:
    return json.loads(text_of(REPO / ".cursor-plugin" / "plugin.json"))


def test_the_desktop_manifest_keeps_to_the_published_schema(desktop):
    assert set(desktop) <= DESKTOP_PROPERTIES
    assert re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", desktop["name"])
    assert set(desktop["author"]) <= {"name", "email"} and desktop["author"]["name"]
    assert all(isinstance(word, str) for word in desktop["keywords"] + desktop["tags"])


def test_the_desktop_app_and_the_terminal_get_the_same_plugin(desktop, manifest):
    for shared in ("name", "version", "description", "author", "homepage", "license", "keywords"):
        assert desktop[shared] == manifest[shared], shared


def test_the_logo_the_desktop_manifest_names_is_a_square_picture_in_the_repository(desktop):
    """The app and its marketplace show the logo on a square plate: the Oracle logo, as on the
    GitHub organizations this repository belongs to."""
    logo = (REPO / desktop["logo"]).read_bytes()
    assert logo.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = int.from_bytes(logo[16:20], "big"), int.from_bytes(logo[20:24], "big")
    assert width == height >= 256


def test_the_desktop_manifest_points_at_the_one_file_of_servers(desktop):
    """The desktop app looks for `mcp.json` and the terminal for `.mcp.json`; the manifest sends the
    desktop app to the terminal's file so that there is one list of servers, not two."""
    assert desktop["mcpServers"] == "./.mcp.json"
    assert (REPO / ".cursor-plugin" / ".." / desktop["mcpServers"]).is_file()
    assert not (REPO / "mcp.json").exists()


# --- the skills ------------------------------------------------------------------------------------


def skills() -> list[Path]:
    return sorted((REPO / "skills").glob("*/SKILL.md"))


def front_matter(skill: Path) -> tuple[dict, str]:
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text_of(skill), re.DOTALL)
    assert match, f"{skill} has no front matter"
    fields = dict(line.split(": ", 1) for line in match.group(1).splitlines())
    return fields, match.group(2)


def test_the_plugin_ships_its_two_skills():
    assert [skill.parent.name for skill in skills()] == ["oci-cloud", "oci-genai-models"]


@pytest.mark.parametrize("skill", skills(), ids=lambda skill: skill.parent.name)
def test_a_skill_is_named_after_its_folder_and_says_when_to_use_it(skill):
    fields, body = front_matter(skill)
    assert set(fields) == {"name", "description"}
    assert fields["name"] == skill.parent.name
    assert 80 <= len(fields["description"]) <= 1024
    assert "Use when" in fields["description"]
    assert len(body.strip()) > 400


@pytest.mark.parametrize("skill", skills(), ids=lambda skill: skill.parent.name)
def test_every_file_a_skill_points_to_exists(skill):
    for path in set(re.findall(r"`((?:scripts|docs|config)/[\w./-]+)`", text_of(skill))):
        assert (REPO / path).is_file(), f"{skill.parent.name} points to {path}"


def test_the_cloud_skill_names_the_tools_the_servers_have(servers):
    """The tool names were read from the pinned servers; a bump of a version has to re-check them."""
    body = text_of(REPO / "skills" / "oci-cloud" / "SKILL.md")
    for tool in (
        "pricing_get_sku",
        "pricing_search_name",
        "describe_oci_operation",
        "invoke_oci_api",
        "list_client_operations",
        "find_oci_api",
        "list_oci_clients",
    ):
        assert f"`{tool}`" in body
    for name in servers:
        assert f"`{name}`" in body


# --- the model catalogue ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def catalogue() -> dict:
    return tomllib.loads(text_of(REPO / "config" / "oci-models.toml"))


def test_the_provider_reads_its_key_from_the_environment(catalogue):
    assert list(catalogue["model_providers"]) == ["oci"]
    provider = catalogue["model_providers"]["oci"]
    assert provider == {
        "base_url": "https://inference.generativeai.us-chicago-1.oci.oraclecloud.com/openai/v1",
        "env_key": "OCI_GENAI_API_KEY",
    }


def test_every_model_is_complete_and_names_its_protocol(catalogue):
    """The protocol is on each model because a model without one failed in testing when two
    providers shared the endpoint; it is never left to a default."""
    assert catalogue["model"], "the catalogue has no model"
    for name, model in catalogue["model"].items():
        assert re.fullmatch(r"oci-[a-z0-9]+(-[a-z0-9]+)*", name), name
        assert set(model) == {"model", "model_provider", "name", "api_backend", "context_window"}, name
        assert re.fullmatch(r"(openai|xai)\.[a-z0-9.-]+", model["model"]), name
        assert model["model_provider"] == "oci", name
        assert model["name"].endswith("(OCI)"), name
        assert model["api_backend"] in ("chat_completions", "responses"), name
        assert isinstance(model["context_window"], int) and model["context_window"] >= 100_000, name


def test_no_model_is_listed_twice(catalogue):
    identifiers = [model["model"] for model in catalogue["model"].values()]
    assert len(identifiers) == len(set(identifiers))


def test_no_key_is_written_into_the_catalogue(catalogue):
    text = text_of(REPO / "config" / "oci-models.toml")
    assert "api_key" not in text.replace("env_key", "")
    assert "extra_headers" not in text


# --- the documents ---------------------------------------------------------------------------------


def test_the_documents_list_every_model_of_the_catalogue(catalogue):
    for document in ("README.md", "docs/models.md"):
        text = text_of(REPO / document)
        for name, model in catalogue["model"].items():
            assert f"`{name}`" in text, f"{document} does not mention {name}"
            if document == "docs/models.md":
                assert f"`{model['model']}`" in text, f"{document} does not mention {model['model']}"


def test_the_models_document_lists_no_model_the_catalogue_lacks(catalogue):
    table = text_of(REPO / "docs" / "models.md").split("## Models that work", 1)[1].split("\n## ", 1)[0]
    assert sorted(re.findall(r"`(oci-[a-z0-9-]+)`", table)) == sorted(catalogue["model"])


def test_every_link_between_documents_leads_to_a_file():
    for document in [REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]:
        for target in re.findall(r"\]\((?!https?://|#|mailto:)([^)#]+)(?:#[^)]*)?\)", text_of(document)):
            assert (document.parent / target).exists(), f"{document.relative_to(REPO)} links to {target}"


def test_every_command_the_documents_give_names_a_script_that_exists():
    for document in [REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]:
        for script in set(re.findall(r"\bscripts/[\w.-]+\.(?:py|sh)\b", text_of(document))):
            assert (REPO / script).is_file(), f"{document.relative_to(REPO)} names {script}"


def test_the_template_placeholders_are_gone():
    for document in ("README.md", "CONTRIBUTING.md", "SECURITY.md"):
        assert "<Solution name>" not in text_of(REPO / document)
        assert "Created from `solution-template`" not in text_of(REPO / document)


# --- the scripts -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "script", [*sorted((REPO / "scripts").glob("*.sh")), *sorted((REPO / "scripts").glob("[!_]*.py"))], ids=lambda path: path.name
)
def test_a_script_can_be_run_as_a_command(script):
    assert os.access(script, os.X_OK), f"{script.name} is not executable"
    assert text_of(script).startswith("#!/usr/bin/env "), f"{script.name} has no interpreter line"


@pytest.mark.parametrize("script", ["oci_models.py", "prepare_mcp_servers.py"])
def test_a_script_has_no_dependency_outside_the_standard_library(script):
    """They run with whatever Python the machine has, before anything is installed."""
    imports = set(re.findall(r"^(?:import|from) ([a-z_]+)", text_of(REPO / "scripts" / script), re.MULTILINE))
    assert imports <= {
        "json",
        "__future__",
        "argparse",
        "dataclasses",
        "os",
        "pathlib",
        "re",
        "shutil",
        "stat",
        "subprocess",
        "sys",
        "tempfile",
        "tomllib",
    }


def test_the_catalogue_the_installer_reads_is_the_one_in_the_repository():
    assert oci_models.CATALOG == REPO / "config" / "oci-models.toml"


# --- what must never be committed --------------------------------------------------------------------

SECRETS = {
    "an OCI identifier of a tenancy, compartment or user": re.compile(r"ocid1\.(tenancy|compartment|user)\.oc\d\.\.[a-z0-9]{20,}"),
    "an OCI identifier of a real resource in a region": re.compile(r"ocid1\.[a-z]+\.oc\d\.[a-z]{2,}(-[a-z]+)+-\d\.[a-z0-9]{20,}"),
    "an OCI Generative AI or OpenAI style key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "an AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "a GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "a home folder of the machine it was written on": re.compile(r"/(Users|home)/(?!you\b|me\b)[a-z][a-z0-9._-]+/"),
}


def test_no_secret_identifier_or_personal_path_is_in_the_repository():
    found = []
    for path in tracked_files():
        if path.name == "uv.lock":
            continue
        text = text_of(path)
        for what, pattern in SECRETS.items():
            match = pattern.search(text)
            if match:
                found.append(f"{path.relative_to(REPO)}: {what}: {match.group(0)[:24]}…")
    assert not found, "\n".join(found)


def test_a_failing_integration_test_cannot_print_the_key():
    """pytest prints the fixtures of a failed test. The one that holds the key must not show it."""
    shown = repr(Grok("grok", Path("home"), "sk-not-a-real-key", {"TOKEN": "not-a-real-token"}))
    assert "not-a-real" not in shown, shown


def stream(*events: dict) -> Run:
    return Run(0, "\n".join(json.dumps(event) for event in events), "")


PRICE_LOOKUP = {
    "type": "tool_call_update",
    "status": "completed",
    "rawOutput": {"type": "MCP", "server_name": "oci-pricing", "output": {"OkayOutput": "{}"}},
}


def test_an_answer_given_before_the_servers_connected_is_told_from_an_answer():
    """Grok Build starts a turn without waiting for the MCP servers and has the model say so. The
    integration tests ask such a prompt again, and only such a prompt."""
    early = stream({"type": "text", "data": "The oci-pricing server is still connecting."})
    assert early.began_before_the_servers_connected()

    answered = stream(PRICE_LOOKUP, {"type": "text", "data": "B93113 costs 0.025 USD per OCPU hour."})
    assert not answered.began_before_the_servers_connected()

    # The model waited, called the tool and mentions the wait: that is an answer.
    waited = stream(PRICE_LOOKUP, {"type": "text", "data": "The server was still connecting at first. B93113 costs 0.025 USD."})
    assert not waited.began_before_the_servers_connected()

    # No tool call and no word of a server: a model that answered from memory, which a test must see.
    from_memory = stream({"type": "text", "data": "B93113 costs 0.03 USD per OCPU hour."})
    assert not from_memory.began_before_the_servers_connected()


def test_no_agent_tool_folder_is_in_the_repository():
    names = {path.relative_to(REPO).parts[0] for path in tracked_files()}
    assert not names & {".claude", ".cursor", ".grok", "CLAUDE.md", "AGENTS.md"}


@pytest.mark.parametrize("name", ["README.md", "LICENSE.txt", "SECURITY.md", "CONTRIBUTING.md", ".github/CODEOWNERS"])
def test_the_files_the_pipeline_requires_of_every_repository_are_here(name):
    assert (REPO / name).read_text().strip()


def test_the_readme_and_the_licence_carry_what_the_pipeline_checks_for():
    """The 'Standard files' job of the pipeline; checked here so `make ci` fails first."""
    assert re.search(r"^## Disclaimer", (REPO / "README.md").read_text(), re.MULTILINE | re.IGNORECASE)
    assert "Universal Permissive License" in (REPO / "LICENSE.txt").read_text()


def test_the_keywords_name_oracle_and_nothing_generic():
    """Keywords decide when Grok Build suggests the plugin. The catalogue sends back generic
    ones such as 'mcp' or 'generative ai': they would suggest it on requests that are not about OCI."""
    keywords = json.loads((REPO / ".grok-plugin" / "plugin.json").read_text())["keywords"]
    assert keywords
    assert all(re.search(r"\b(oracle|oci)\b", word) for word in keywords), keywords


def test_the_plugin_has_no_hooks_and_runs_nothing_at_install_time():
    """What the README tells a reviewer of the catalogue."""
    for manifest in (".grok-plugin/plugin.json", ".cursor-plugin/plugin.json"):
        assert "hooks" not in json.loads((REPO / manifest).read_text())
    assert not (REPO / "hooks").exists()

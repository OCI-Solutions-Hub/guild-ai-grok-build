"""The plugin, installed into the real grok command from a copy of the repository: what grok
says it loaded, whether the MCP servers start, and an OCI model using them and the skills."""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

from scripts import oci_models

from .conftest import WHY_NOT, Grok, ask_once_the_servers_have_connected


def test_grok_accepts_the_manifest(grok, plugin_source):
    validated = grok("plugin", "validate", str(plugin_source))
    assert validated.returncode == 0, validated.stdout + validated.stderr
    assert "Plugin manifest is valid" in validated.stdout


def test_grok_loads_the_skills_and_the_servers_of_the_installed_plugin(grok_with_plugin):
    loaded = grok_with_plugin("inspect", "--json").json()
    plugins = {plugin["name"]: plugin for plugin in loaded["plugins"]}
    assert plugins["oci"]["enabled"] and plugins["oci"]["trusted"]
    assert plugins["oci"]["provides"] == {"skills": 2, "agents": 0, "hooks": False, "mcpServers": 2}

    from_plugin = {"type": "plugin", "plugin_name": "oci"}
    skills = {skill["name"] for skill in loaded["skills"] if from_plugin.items() <= skill["source"].items()}
    servers = {server["name"] for server in loaded["mcpServers"] if from_plugin.items() <= server["source"].items()}
    assert skills == {"oci-cloud", "oci-genai-models"}
    assert servers == {"oci-api", "oci-pricing"}


def started_by_hand(grok: Grok, command: list[str]) -> str:
    """What a server prints when it is started the way Grok Build starts it and nobody talks to
    it: the reason, when `grok mcp doctor` only says that the handshake failed."""
    try:
        done = subprocess.run(
            command, check=False, capture_output=True, text=True, env=grok.environment(), stdin=subprocess.DEVNULL, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    return f"exit {done.returncode}\n{(done.stdout + done.stderr)[-3000:]}"


# Oracle's OCI API server 3.0.0 ends with this on Windows, before it answers anything.
REFUSES_WINDOWS = "OCI API MCP audit logging requires Linux or macOS"


def test_both_servers_start_and_offer_their_tools(grok_with_plugin, plugin_source):
    """On Windows the OCI API server does not start, by its own decision, and the pricing server
    does. That is what docs/plugin.md says; when the server starts there too, this fails and
    the section can go."""
    report = grok_with_plugin("mcp", "doctor", "--json").json()
    servers = {server["name"]: server for server in report["servers"]}
    declared = json.loads((plugin_source / ".mcp.json").read_text())["mcpServers"]
    wrong = []
    for name, tools in (("oci-api", 2), ("oci-pricing", 3)):
        labels = [check["label"] for check in servers[name]["checks"]]
        works = servers[name]["healthy"] and f"{tools} tools discovered" in labels
        if name == "oci-api" and os.name == "nt":
            by_hand = started_by_hand(grok_with_plugin, [declared[name]["command"], *declared[name]["args"]])
            if works or REFUSES_WINDOWS not in by_hand:
                wrong.append(f"oci-api on Windows no longer ends with {REFUSES_WINDOWS!r}: update docs/plugin.md\n{by_hand}")
        elif not works:
            by_hand = started_by_hand(grok_with_plugin, [declared[name]["command"], *declared[name]["args"]])
            wrong.append(f"{name}: {json.dumps(servers[name]['checks'])}\nstarted by hand: {by_hand}")
    assert not wrong, "\n\n".join(wrong)


def test_an_oci_model_looks_up_a_price_through_the_pricing_server(grok_with_plugin, driver, tmp_path):
    run = ask_once_the_servers_have_connected(
        grok_with_plugin,
        "Use the oci-pricing tools to look up the OCI SKU B93113 in USD. Reply with the product name and the unit price.",
        driver,
        tmp_path,
        sandbox="oci",
        stream=True,
    )
    answers = [json.loads(answer) for answer in run.mcp_results("oci-pricing", "pricing_get_sku")]
    assert answers, run.describe()
    assert answers[-1]["partNumber"] == "B93113"
    assert answers[-1]["currencyCode"] == "USD"
    # The answer the person reads carries what the tool returned, not a figure of the model's own.
    assert str(answers[-1]["value"]) in run.text(), run.describe()


@pytest.mark.parametrize("model", oci_models.catalog_models())
def test_every_catalogue_model_uses_the_plugins_tools_three_times_over(model, grok_with_plugin, tmp_path):
    """A model can pass the coding task, one tool call at a time, and still fail when a turn asks
    for several tools: Grok 4.7 and 4.6 did, in about half of their sessions, with "tool_call_id
    ... not found in 'tool_calls' of previous message" (docs/models.md). One good answer does not
    show that, so each model answers three times."""
    question = "What is the list price of OCI part number B93113? Use the pricing tools. Answer in one line of plain text."
    failed = []
    for attempt in range(3):
        run = ask_once_the_servers_have_connected(grok_with_plugin, question, model, tmp_path / str(attempt), sandbox="oci", stream=True)
        priced = [
            result
            for result in run.tool_results()
            if result.get("server_name") == "oci-pricing" and "OkayOutput" in result.get("output", {})
        ]
        if run.returncode != 0 or not priced or not run.text().strip():
            failed.append(f"attempt {attempt + 1}: {run.describe()}\n{run.stdout[-600:]}")
    assert not failed, f"{model} failed {len(failed)} of 3 times:\n" + "\n\n".join(failed)


def test_an_oci_model_reads_command_help_through_the_api_server(grok_with_plugin, driver, tmp_path):
    """The help tool needs no OCI credentials, so this shows the server works on any machine."""
    run = ask_once_the_servers_have_connected(
        grok_with_plugin,
        "Call the oci-api MCP server's get_oci_command_help tool with the command 'iam region list'. Then reply with the word DONE.",
        driver,
        tmp_path,
        sandbox="oci",
        stream=True,
    )
    answers = run.mcp_results("oci-api", "get_oci_command_help")
    assert answers, run.describe()
    assert "oci iam region list" in answers[-1]


def test_without_the_sandbox_profile_the_servers_are_cut_off_which_is_why_the_documents_give_one(grok_with_plugin, driver, tmp_path):
    """Pins the reason docs/plugin.md tells people who use --sandbox to add the profile. When this
    starts to pass a lookup, Grok Build changed and the section can go."""
    if not grok_with_plugin.sandboxed:
        pytest.skip(f"Grok Build's sandbox does not start on this machine ({WHY_NOT})")
    run = grok_with_plugin.ask(
        "Use the oci-pricing tools to look up the OCI SKU B93113 in USD. Reply with the unit price.", driver, tmp_path, stream=True
    )
    assert not run.mcp_results("oci-pricing", "pricing_get_sku"), (
        "the built-in workspace sandbox now lets the MCP servers start: update docs/plugin.md"
    )


def test_an_oci_model_follows_the_models_skill_and_runs_its_script(grok_with_plugin, driver, tmp_path):
    run = grok_with_plugin.ask(
        "What base_url does Grok Build need for OCI Generative AI models in the region eu-frankfurt-1? "
        "Use the oci-genai-models skill and its script. Do not change any file.",
        driver,
        tmp_path,
        stream=True,
    )
    commands = [call.get("command", "") for call in run.tool_inputs()]
    assert any(re.search(r"scripts/oci_models\.py show .*eu-frankfurt-1", command) for command in commands), run.describe()
    assert "https://inference.generativeai.eu-frankfurt-1.oci.oraclecloud.com/openai/v1" in run.text(), run.describe()
    # "Do not change any file": the configuration still names the region it was set up with.
    assert "eu-frankfurt-1" not in (grok_with_plugin.home / ".grok" / "config.toml").read_text()


def test_the_api_server_uses_the_profile_named_in_the_environment(grok_with_plugin, driver, tmp_path):
    """The plugin passes no variable to the server, so this is what makes OCI_CONFIG_PROFILE work.
    No OCI credentials: a made-up configuration, and a profile that is not in it."""
    oci_folder = grok_with_plugin.home / ".oci"
    oci_folder.mkdir()
    (oci_folder / "config").write_text(
        "[DEFAULT]\nuser=ocid1.user.oc1..example\nfingerprint=00:00\ntenancy=ocid1.tenancy.oc1..example\n"
        "region=us-ashburn-1\nkey_file=/nonexistent.pem\n"
    )
    (oci_folder / "config").chmod(0o600)
    prompt = "Use the oci-api MCP server's run_oci_command tool to run 'iam region list'. Reply with the error text if it fails."
    try:
        default = ask_once_the_servers_have_connected(grok_with_plugin, prompt, driver, tmp_path / "default", sandbox="oci", stream=True)
        grok_with_plugin.extra_env["OCI_CONFIG_PROFILE"] = "NOT_IN_THE_FILE"
        missing = ask_once_the_servers_have_connected(grok_with_plugin, prompt, driver, tmp_path / "missing", sandbox="oci", stream=True)
    finally:
        grok_with_plugin.extra_env.pop("OCI_CONFIG_PROFILE", None)
        (oci_folder / "config").unlink()
        oci_folder.rmdir()

    with_default = default.mcp_results("oci-api", "run_oci_command")
    with_missing = missing.mcp_results("oci-api", "run_oci_command")
    assert with_default and with_missing, default.describe() + missing.describe()
    # DEFAULT is found and the command gets as far as the key file; the other profile is not found.
    assert "selected OCI profile" in with_missing[-1]
    assert "selected OCI profile" not in with_default[-1]


@pytest.mark.skipif(
    not os.environ.get("GROK_BUILD_TEST_OCI_PROFILE"), reason="GROK_BUILD_TEST_OCI_PROFILE is not set: no OCI profile to call OCI with"
)
def test_an_oci_model_runs_a_read_only_oci_command_with_the_users_profile(grok_with_plugin, driver, tmp_path):
    oci_folder = grok_with_plugin.home / ".oci"
    if not oci_folder.exists():
        oci_folder.symlink_to(os.path.expanduser("~/.oci"))
    grok_with_plugin.extra_env["OCI_CONFIG_PROFILE"] = os.environ["GROK_BUILD_TEST_OCI_PROFILE"]
    run = ask_once_the_servers_have_connected(
        grok_with_plugin,
        "Use the oci-api MCP server's run_oci_command tool to run 'iam region list'. Reply with the number of regions it returned.",
        driver,
        tmp_path,
        sandbox="oci",
        stream=True,
    )
    answers = run.mcp_results("oci-api", "run_oci_command")
    assert answers, run.describe()
    assert re.search(r"[a-z]{2}-[a-z]+-\d", answers[-1]), answers[-1][:500]

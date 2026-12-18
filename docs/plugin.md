# The OCI plugin for Grok Build

A Grok Build plugin is a folder of skills and MCP server definitions that installs in one
step. This repository is one: the manifest is [.grok-plugin/plugin.json](../.grok-plugin/plugin.json),
the servers are in [.mcp.json](../.mcp.json) and the skills in [skills/](../skills).

This page is about the `grok` command. The same servers and skills are offered to the desktop
app through a second manifest: see [desktop.md](desktop.md).

## What is in it

| Part | What it is |
|---|---|
| `oci-pricing` | Oracle's [OCI Pricing MCP server](https://github.com/oracle/mcp/tree/main/src/oci-pricing-mcp-server), version 0.3.1. Tools: `pricing_get_sku`, `pricing_search_name`, `ping`. It reads Oracle's public price list and needs no credentials. |
| `oci-api` | Oracle's [OCI API MCP server](https://github.com/oracle/mcp/tree/main/src/oci-api-mcp-server), version 3.0.0. Tools: `run_oci_command`, `get_oci_command_help`. It runs OCI CLI commands with your profile. |
| `oci-cloud` skill | Tells the agent which server to use for what, to read before it writes, and to show you a command and wait for a yes before anything that creates, changes or deletes. |
| `oci-genai-models` skill | Tells the agent how to add the OCI models with `scripts/oci_models.py` and how to read their errors. |

Both servers are pinned to one version, so a new release of a server does not change what
runs on your machine until this repository says so. They are started with `uvx`, which
downloads them from PyPI.

## Install

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git
cd guild-ai-grok-build
grok plugin install . --trust
scripts/prepare-mcp-servers.sh
grok mcp doctor
```

`--trust` is what lets the plugin's MCP servers and skills load; without it Grok Build lists
the plugin and runs nothing of it. `grok plugin details oci` shows what was installed, and
`grok plugin uninstall oci` removes it.

`scripts/prepare-mcp-servers.sh` is not optional on a first install. Grok Build gives a
server 30 seconds to start and has no setting a plugin can use to change that; the first
start of `oci-api` downloads about 65 MB, and on a slow connection the session then shows the
server as timed out. The script downloads both servers ahead of time.

Even then a server takes a second or two to start, and Grok Build does not hold the first
question until it has: it tells the model to leave the server's tools alone for now. In a
one-shot run (`grok -p "..."`) the answer can then be that the `oci-pricing` server "is still
connecting", with no tool call. Ask again. In a session it only matters for a question sent
in its first seconds.

## Credentials

`oci-pricing` needs none.

`oci-api` uses an OCI CLI profile from `~/.oci/config`: the one named by the environment
variable `OCI_CONFIG_PROFILE`, or `DEFAULT`. Set the variable before you start `grok`:

```bash
export OCI_CONFIG_PROFILE=MY_PROFILE
export OCI_CLI_REGION=us-ashburn-1     # optional: otherwise the profile's region
grok
```

Session-token profiles work as long as the session is valid; renew one with
`oci session authenticate --profile-name MY_PROFILE --region <region>`. The server decides how
to authenticate from the profile, and rejects `--profile`, `--auth` and `--region` in a
command, so the agent cannot switch identity or region inside a session.

The server acts with everything that profile may do. Use a profile whose IAM policies fit what
you want an agent to be able to do. It keeps an audit log of the commands it ran in
`~/.oci-api-mcp-server/`.

## With a sandbox

Grok Build's `--sandbox workspace` lets a session write only to the working folder,
`~/.grok` and the temporary folders. The MCP servers are started inside that sandbox, and
they need two more places: `uvx` writes to uv's cache and tool folders, and `oci-api` writes
its audit log. Without them the servers do not start and the session has no OCI tools; the
agent says that no MCP tools are available.

`scripts/prepare-mcp-servers.sh` prints a sandbox profile with the right folders for your
machine. Put it in `~/.grok/sandbox.toml`:

```toml
[profiles.oci]
extends = "workspace"
read_write = ["~/.cache/uv", "~/.local/share/uv/tools", "~/.oci-api-mcp-server"]
```

and start with `grok --sandbox oci`. The script also creates `~/.oci-api-mcp-server` private
to you: the server refuses an audit folder that others can read, and that is what the sandbox
creates when the folder does not exist yet.

Without `--sandbox` (the default) none of this applies.

### On Windows

Checked with Grok Build 1.0.112 on Windows Server (the pipeline's machine), without a model:

| | On Windows |
|---|---|
| Install the plugin, load both skills | Works |
| `oci-pricing` | Works |
| `oci-api` | **Does not start** |
| Prepare the servers | `python scripts\prepare_mcp_servers.py` (the `.sh` is for macOS and Linux) |

`oci-api` ends at once with `OCI API MCP audit logging requires Linux or macOS`. That is a
decision of Oracle's server (version 3.0.0, the newest), which has no setting to change it;
`grok mcp doctor` shows it as "handshake failed". On Windows, use the plugin for prices and skills, or
run Grok Build inside WSL, where the server sees Linux (WSL was not tried here).

### On Ubuntu

On Ubuntu 23.10 and later, `grok --sandbox` with any profile ends at once with

```
bwrap: setting up uid map: Permission denied
```

This is not about the plugin. Grok Build's sandbox on Linux is bubblewrap, and these Ubuntu
versions refuse a program an unprivileged user namespace unless an AppArmor profile allows
it; a stock Ubuntu 24.04 desktop has none for `bwrap`. Check with `bwrap --ro-bind / / true`.
Allowing it is an administrator's decision for the machine; until then, run `grok` without
`--sandbox`, where the models and the plugin work as described.

## Updating

Pull the repository and install again:

```bash
git pull
grok plugin uninstall oci --confirm
grok plugin install . --trust
scripts/prepare-mcp-servers.sh
```

## Where it is published

Nowhere yet. The plugin installs from a clone of this repository. Listing it in xAI's plugin
marketplace (`xai-org/plugin-marketplace`) needs this repository to be public and a pull
request there that pins a commit of it.

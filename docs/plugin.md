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
| `oci-sdk` | Oracle's [OCI Cloud MCP server](https://github.com/oracle/mcp/tree/main/src/oci-cloud-mcp-server), version 2.4.0. Tools: `describe_oci_operation`, `invoke_oci_api`, `list_client_operations`, `find_oci_api`, `list_oci_clients`. It describes the operations of the OCI API and calls them through the OCI Python SDK with your profile. |
| `oci-cloud` skill | Tells the agent which server to use for what, to describe an operation before it calls it, to read before it writes, and to show you a call and wait for a yes before anything that creates, changes or deletes. |
| `oci-genai-models` skill | Tells the agent how to add the OCI models with `scripts/oci_models.py` and how to read their errors. |

Both servers are pinned to one version, so a new release of a server does not change what
runs on your machine until this repository says so. They are started with `uvx`, which
downloads them from PyPI.

### Describe, then use

`oci-sdk` does not run the OCI CLI. It works from the OCI Python SDK, which has a method for
each operation of the OCI API and a model for each request, so the agent can ask what an
operation takes before it calls it:

| Step | Tool | What comes back |
|---|---|---|
| Find the operation | `list_client_operations`, `find_oci_api` | The operations of a service, each with its signature: `list_instances(compartment_id, **kwargs)` |
| Describe it | `describe_oci_operation` | Required and optional parameters, whether the result is paginated, and the fields of the request: `create_vcn` takes `create_vcn_details`, whose fields are `cidr_blocks`, `compartment_id`, `display_name`, `dns_label` and nine more |
| Use it | `invoke_oci_api` | The call, with the client class, the operation and its parameters as JSON |

The first two need no credentials. `invoke_oci_api` answers a list with a count and a sample
of a few items unless it is asked for `result_mode: "full"`; the skill tells the agent so,
and never to present a sample as the whole list. The description of a request gives the names
of its fields, not their types.

Version 0.1.0 of the plugin had Oracle's OCI API server (`oci-api`) in this place, which ran
OCI CLI commands. It was replaced because a CLI command and its help text do not show the
shape of a request, and because a server that runs commands is more than the task needs.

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
start of `oci-sdk` downloads the OCI Python SDK, about 40 MB (350 MB on disk with the rest of
its environment), and on a slow connection the session then shows the
server as timed out. The script downloads both servers ahead of time.

Even then a server takes a second or two to start, and Grok Build does not hold the first
question until it has: it tells the model to leave the server's tools alone for now. In a
one-shot run (`grok -p "..."`) the answer can then be that the `oci-pricing` server "is still
connecting", with no tool call. Ask again. In a session it only matters for a question sent
in its first seconds.

## Credentials

`oci-pricing` needs none.

`oci-sdk` uses an OCI CLI profile from `~/.oci/config`: the one named by the environment
variable `OCI_CONFIG_PROFILE`, or `DEFAULT`. Set the variable before you start `grok`:

```bash
export OCI_CONFIG_PROFILE=MY_PROFILE
export OCI_REGION=us-ashburn-1     # optional: otherwise the profile's region
grok
```

Session-token profiles work as long as the session is valid; renew one with
`oci session authenticate --profile-name MY_PROFILE --region <region>`. The server decides how
to authenticate from the profile, and no tool takes a profile or a region, so the agent cannot
switch identity or region inside a session. A profile that is missing, or whose key file
cannot be read, gives "Unable to load the selected OCI profile".

The server acts with everything that profile may do, and refuses nothing of it: it has no
list of operations it will not call. Use a profile whose IAM policies fit what you want an
agent to be able to do. The skill's rule, and Grok Build's own permission prompts, are what
stand between a question and a change.

The server writes a line for each operation it called, with OCI's request ID or the error
OCI returned, to `/tmp/audit.log`. The name is fixed in the server, and a server that cannot
write to the file does not start: `PermissionError: [Errno 13] Permission denied:
'/tmp/audit.log'`. That is what a second user of the same machine gets, because the file
belongs to whoever started the server first.

## With a sandbox

Grok Build's `--sandbox workspace` lets a session write only to the working folder,
`~/.grok` and the temporary folders. The MCP servers are started inside that sandbox, and
they need two more places: `uvx` writes to uv's cache and tool folders. Without them the
servers do not start and the session has no OCI tools; the agent says that no MCP tools are
available.

`scripts/prepare-mcp-servers.sh` prints a sandbox profile with the right folders for your
machine. Put it in `~/.grok/sandbox.toml`:

```toml
[profiles.oci]
extends = "workspace"
read_write = ["~/.cache/uv", "~/.local/share/uv/tools"]
```

and start with `grok --sandbox oci`.

Without `--sandbox` (the default) none of this applies.

### On Windows

Checked with Grok Build 1.0.112 on Windows Server (the pipeline's machine), without a model:

| | On Windows |
|---|---|
| Install the plugin, load both skills | Works |
| `oci-pricing` | Works |
| `oci-sdk` | **Starts only when the drive has a `\tmp` folder** |
| Prepare the servers | `python scripts\prepare_mcp_servers.py` (the `.sh` is for macOS and Linux) |

`oci-sdk` opens its log as it starts, under the name `/tmp/audit.log`, which is fixed in
Oracle's server (version 2.4.0, the newest). On Windows that is `\tmp\audit.log` on the drive
of the folder Grok Build was started in. Without the folder the server ends with
`FileNotFoundError: [Errno 2] No such file or directory: 'C:\\tmp\\audit.log'`, and
`grok mcp doctor` shows it as "handshake failed". Make the folder once on each drive you work
on:

```bat
mkdir C:\tmp
```

With it, `grok mcp doctor` finds the server healthy with its five tools. No call to OCI was
made from Windows. The server that `oci-sdk` replaced, `oci-api`, did not start on Windows at
all.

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

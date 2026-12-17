---
name: oci-cloud
description: Work with Oracle Cloud Infrastructure (OCI) through the oci-api and oci-pricing MCP servers of this plugin. Use when the user asks to list, inspect, create or change OCI resources (compute, networking, object storage, databases, IAM, Generative AI), to run an OCI CLI command, or for an OCI list price.
---

# Working on OCI

Two MCP servers come with this plugin. Both are published by Oracle (github.com/oracle/mcp).

| Server | Tools | Credentials |
|---|---|---|
| `oci-pricing` | `pricing_get_sku`, `pricing_search_name`, `ping` | none: Oracle's public price list |
| `oci-api` | `get_oci_command_help`, `run_oci_command` | the user's OCI CLI profile |

## Prices

Use `pricing_get_sku` when the user gives a part number (for example `B93113`), otherwise
`pricing_search_name`. Always pass the currency the user asked for. These are list prices:
say so, and that they are not a quote and leave out negotiated discounts and taxes.

## OCI CLI commands

`run_oci_command` runs an OCI CLI command with the user's own permissions. Pass the command
without the leading `oci`.

- The server owns authentication. Do not add `--profile`, `--auth`, `--config-file`,
  `--region` or `--endpoint`: it rejects them. The profile is `OCI_CONFIG_PROFILE` (default
  `DEFAULT`) and the region is the profile's, or `OCI_CLI_REGION`. To use another profile or
  region the user sets those variables and starts a new session.
- When unsure of a command or its options, call `get_oci_command_help` first instead of
  guessing.
- Most commands need a compartment. Ask for its OCID, or find it with
  `iam compartment list --compartment-id-in-subtree true --all`.
- Read before you write. `list` and `get` commands may be run as needed.
- Before any command that creates, changes, moves, stops or deletes something, show the user
  the exact command, the compartment and the region, say what it will do and what it costs
  when that is known, and wait for a clear yes. One yes covers one command.
- Never print or store secrets a command returns (auth tokens, API key secrets, passwords,
  private keys). Say that the value was returned and where the user can read it.
- An expired session token gives an authentication error. The user renews it with
  `oci session authenticate --profile-name <profile> --region <region>`; you cannot do it for
  them, it opens a browser.

## When a server does not start

On Windows the `oci-api` server does not start at all: it ends with "OCI API MCP audit logging
requires Linux or macOS". Say so; `oci-pricing` works on Windows, and Grok Build inside WSL is
Linux to the server (not tested).

Run `scripts/prepare-mcp-servers.sh` from the plugin root once (on Windows:
`python scripts\prepare_mcp_servers.py`), then check with
`grok mcp doctor`. It covers the two known causes:

- Grok Build gives an MCP server 30 seconds to start, and the first start of `oci-api`
  downloads about 65 MB. The script downloads both servers ahead of time.
- Under `--sandbox`, the servers cannot write to uv's cache or to the `oci-api` audit log
  folder, and the session shows no MCP tools. The script prints the sandbox profile that
  allows it.

Both servers need `uvx` (https://docs.astral.sh/uv/).

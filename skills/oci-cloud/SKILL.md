---
name: oci-cloud
description: Work with Oracle Cloud Infrastructure (OCI) through the oci-sdk and oci-pricing MCP servers of this plugin. Use when the user asks to list, inspect, create or change OCI resources (compute, networking, object storage, databases, IAM, Generative AI), to call an OCI API operation, or for an OCI list price.
---

# Working on OCI

Two MCP servers come with this plugin. Both are published by Oracle (github.com/oracle/mcp).

| Server | Tools | Credentials |
|---|---|---|
| `oci-pricing` | `pricing_get_sku`, `pricing_search_name`, `ping` | none: Oracle's public price list |
| `oci-sdk` | `describe_oci_operation`, `invoke_oci_api`, `list_client_operations`, `find_oci_api`, `list_oci_clients` | the user's OCI CLI profile |

## Prices

Use `pricing_get_sku` when the user gives a part number (for example `B93113`), otherwise
`pricing_search_name`. Always pass the currency the user asked for. These are list prices:
say so, and that they are not a quote and leave out negotiated discounts and taxes.

## OCI API operations

`oci-sdk` calls the OCI API through the OCI Python SDK, with the user's own permissions. An
operation is a client class, a method of it and the method's keyword arguments:
`oci.core.ComputeClient`, `list_instances`, `{"compartment_id": "ocid1.compartment..."}`.
There is no OCI CLI behind it: do not write `oci ...` commands for it.

Describe, then use:

1. Find the operation. When the service is clear, `list_client_operations` with its client
   class and a short `query` (`"instance"`, `"bucket"`). When it is not, `find_oci_api` with
   two or three words (`"list buckets"`), not a sentence; its first call in a session takes
   some seconds. `list_oci_clients` lists every client class.
2. `describe_oci_operation` before the first call of an operation: it returns the required
   and optional parameters, whether the result is paginated, and the fields of the request
   model (`create_vcn_details` takes the fields of `CreateVcnDetails`). Do not guess
   parameter names.
3. `invoke_oci_api` with `client_fqn`, `operation` and `params` in snake_case, as the SDK
   takes them. A request model is a JSON object of its fields.

Reading the result of `invoke_oci_api`:

- A list comes back as a summary by default: a count and a sample of a few items. For the
  items themselves pass `result_mode: "full"`, with `fields` (for example
  `["id", "display_name", "lifecycle_state"]`) and `max_results` to keep the answer small.
- `result_meta.has_more_results` and `result_meta.truncated` say whether there is more than
  what was returned. Never present a sample or a capped list as the whole list.
- A failure comes back in an `error` field of an answer that otherwise looks successful.
  Read it, and report it as it is.

Rules:

- The server owns authentication. The profile is `OCI_CONFIG_PROFILE` (default `DEFAULT`)
  from `~/.oci/config`, and the region is the profile's, or `OCI_REGION`. To use another
  profile or region the user sets those variables and starts a new session. "Unable to load
  the selected OCI profile" means the profile is missing or its key file cannot be read.
- Never make up an OCID, and never read `~/.oci/config` or run a script to get one. An OCID
  comes from the user or from an answer of the server.
- The tenancy OCID is needed often (`list_region_subscriptions`, `list_compartments` from the
  root, `get_tenancy`) and no tool returns it by name. Get it with one call:
  `oci.resource_search.ResourceSearchClient`, `search_resources`, `params`
  `{"search_details": {"type": "Structured", "query": "query compartment resources"}}`,
  `fields` `["display_name", "compartment_id"]`, `result_mode` `"full"`. A `compartment_id`
  that begins with `ocid1.tenancy.` is the tenancy OCID. If none does, ask the user for it.
- Most operations need a compartment. Ask for its OCID, or find it with
  `oci.identity.IdentityClient`, `list_compartments`, with the tenancy OCID as
  `compartment_id`; add `compartment_id_in_subtree` true for the compartments below the
  first level as well.
- Read before you write. `list_`, `get_` and `summarize_` operations may be called as needed.
- Before any operation that creates, changes, moves, stops or deletes something, show the
  user the client, the operation and the parameters, the compartment and the region, say
  what it will do and what it costs when that is known, and wait for a clear yes. One yes
  covers one call. The server itself refuses nothing the profile is allowed to do.
- Never print or store secrets an operation returns (auth tokens, API key secrets,
  passwords, private keys). Say that the value was returned and where the user can read it.
- An expired session token gives an authentication error. The user renews it with
  `oci session authenticate --profile-name <profile> --region <region>`; you cannot do it for
  them, it opens a browser.

## When a server does not start

On Windows `oci-sdk` ends with "No such file or directory" and a path that ends in
`\tmp\audit.log` until that drive has a `\tmp` folder: the user makes it once, with
`mkdir C:\tmp` for drive C. On macOS and Linux, "Permission denied: '/tmp/audit.log'" means
the file belongs to another user of the machine.

Run `scripts/prepare-mcp-servers.sh` from the plugin root once (on Windows:
`python scripts\prepare_mcp_servers.py`), then check with
`grok mcp doctor`. It covers the two known causes:

- Grok Build gives an MCP server 30 seconds to start, and the first start of `oci-sdk`
  downloads the OCI Python SDK, about 40 MB. The script downloads both servers ahead of
  time.
- Under `--sandbox`, the servers cannot write to uv's cache, and the session shows no MCP
  tools. The script prints the sandbox profile that allows it.

Both servers need `uvx` (https://docs.astral.sh/uv/).

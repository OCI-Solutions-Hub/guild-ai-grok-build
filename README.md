# OCI for Grok Build

Run [Grok Build](https://x.ai/cli) (the coding agent formerly called Cursor) on models hosted
by Oracle Cloud Infrastructure, and give it OCI's tools. Two parts, usable separately:

1. **Models.** A tested configuration that adds OCI Generative AI models (GPT-5.5, GPT-5.2,
   GPT-5.3 Codex, GPT-4.1, gpt-oss-120b, Grok 4.20) to the `grok` model picker. Model
   requests go to the OCI endpoint of your region, and no xAI sign-in is needed.
2. **Plugin.** A plugin with Oracle's MCP servers for the OCI CLI and the OCI price list, and
   two skills that tell the agent how to use them.

| | Terminal (`grok`) | Desktop app |
|---|---|---|
| OCI models | Tested end to end | Not possible: the app has no setting for an OCI endpoint |
| Plugin (OCI tools and skills) | Tested end to end | Run by hand in the app on Ubuntu 24.04: both servers, both skills, a price lookup |

[docs/desktop.md](docs/desktop.md) explains the desktop column.

- **Guild:** `ai`
- **Repository:** `guild-ai-grok-build`
- **Owners:** see [.github/CODEOWNERS](.github/CODEOWNERS)
- **Status:** `experimental`. Tested on 17 December 2026 with Grok Build CLI 1.0.112 on macOS
  (arm64) and on Ubuntu 24.04 (x86_64) against `us-chicago-1`. On Ubuntu, `grok --sandbox`
  needs a change by an administrator first: [docs/plugin.md](docs/plugin.md#on-ubuntu). On
  Windows, checked without a model: the installer, the plugin, its skills and the pricing
  server work; Oracle's `oci-api` server does not start there
  ([docs/plugin.md](docs/plugin.md#on-windows)), and no model session has been run.

## Requirements

| For | You need |
|---|---|
| The models | The `grok` command, `python3` (3.9 or later), and an OCI Generative AI API key |
| The plugin | The `grok` command and [`uv`](https://docs.astral.sh/uv/) (for `uvx`) |
| The plugin's OCI CLI server | An OCI CLI profile in `~/.oci/config` |

An OCI Generative AI API key is not an OCI IAM API key: [docs/models.md](docs/models.md#the-api-key)
says how to get one and which IAM policy it needs.

## Run Grok Build on OCI models

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git
cd guild-ai-grok-build

python3 scripts/oci_models.py add --region us-chicago-1   # the region of your API key
export OCI_GENAI_API_KEY=...                               # in your shell profile, not in a file here

grok models                # lists the oci-* models
grok -m oci-gpt-5-5        # or /model oci-gpt-5-5 inside a session
```

The script changes only the tables it owns in `~/.grok/config.toml`, keeps the previous file
as `config.toml.bak`, and puts it back if `grok` cannot load the result. Run it again to
change the region or pick up a newer catalogue; `remove` takes the models out, and `show`
prints the tables for those who would rather paste them.

| Name in Grok Build | OCI model | Protocol |
|---|---|---|
| `oci-gpt-5-5` | `openai.gpt-5.5` | Responses |
| `oci-gpt-5-2` | `openai.gpt-5.2` | Responses |
| `oci-gpt-5-3-codex` | `openai.gpt-5.3-codex` | Responses |
| `oci-gpt-4-1` | `openai.gpt-4.1` | Chat Completions |
| `oci-gpt-oss-120b` | `openai.gpt-oss-120b` | Chat Completions |
| `oci-grok-4-20` | `xai.grok-4.20-0309-non-reasoning` | Chat Completions |

Each of them wrote a file and ran a command through the real CLI. Gemini, Llama and Cohere
models do not work with Grok Build on this endpoint today; [docs/models.md](docs/models.md)
has the errors and the reasons, and how to add a model of your own.

## Install the plugin

From the clone:

```bash
grok plugin install . --trust
scripts/prepare-mcp-servers.sh     # once: downloads the servers, prepares their folders
grok mcp doctor                    # both servers: healthy
```

Then ask in a session, for example: *"What does OCI SKU B93113 cost in USD?"* or *"List the
compute instances in compartment X."*

| Part | What it does | Credentials |
|---|---|---|
| MCP server `oci-pricing` | Looks up OCI list prices by part number or name | none |
| MCP server `oci-api` | Runs OCI CLI commands and reads their help | your OCI CLI profile |
| Skill `oci-cloud` | How to use both servers: read first, ask before any change | |
| Skill `oci-genai-models` | Adds, moves and repairs the OCI models above | |

`oci-api` acts with your own OCI permissions. The skill tells the agent to show you the
command and wait for a yes before anything that creates, changes or deletes; Grok Build's
own permission prompts apply as well. If you run Grok Build with `--sandbox`, the servers
need a sandbox profile: [docs/plugin.md](docs/plugin.md#with-a-sandbox).

### What the plugin connects to

Stated in full, because a plugin runs on your machine:

| What | Connects to | With |
|---|---|---|
| `uvx`, first start of each server | PyPI, to download the two pinned Oracle packages | nothing |
| `oci-pricing` | Oracle's public price list, `apexapps.oracle.com` | nothing |
| `oci-api` | The OCI API endpoints your commands address, through the OCI CLI | your OCI CLI profile |

The plugin has no hooks, runs nothing at install time and sends no telemetry. `oci-api` runs
`oci` commands and nothing else, and keeps an audit log of them in `~/.oci-api-mcp-server/`.

## What this does not cover

- **OCI models in the desktop app** (the former Cursor editor). Its own-key list is OpenAI,
  Anthropic, Google, Azure OpenAI and AWS Bedrock, and it sends keys and requests through
  the vendor's servers: see [docs/desktop.md](docs/desktop.md).
- **A listing in a plugin marketplace.** The plugin installs from this repository. It has been
  submitted to the terminal's catalogue
  ([xai-org/plugin-marketplace#2803](https://github.com/xai-org/plugin-marketplace/pull/2803))
  and to the desktop app's marketplace; both are waiting for review and neither lists it yet.
- **What else the CLI sends.** The models were tested with no xAI sign-in and with telemetry
  off, but the CLI's network traffic was not inspected.

## Development

```bash
make ci             # install, lint and the unit tests: what the pipeline runs
make integration    # the real grok command against OCI; needs grok and OCI_GENAI_API_KEY
```

[docs/testing.md](docs/testing.md) says what each layer proves and what it costs. The
pipeline ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs `ruff`, `shellcheck` and
the unit tests; a pull request merges only when the `Required` check is green and a code
owner has approved.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

[Universal Permissive License 1.0](LICENSE.txt).

Oracle and the Oracle logo ([assets/logo.png](assets/logo.png)) are trademarks of Oracle and/or
its affiliates. The licence covers the code and the documents, not the trademarks.

## Disclaimer

ORACLE AND ITS AFFILIATES DO NOT PROVIDE ANY WARRANTY WHATSOEVER, EXPRESS OR IMPLIED, FOR
ANY SOFTWARE, MATERIAL OR CONTENT OF ANY KIND CONTAINED OR PRODUCED WITHIN THIS REPOSITORY,
AND IN PARTICULAR SPECIFICALLY DISCLAIM ANY AND ALL IMPLIED WARRANTIES OF TITLE,
NON-INFRINGEMENT, MERCHANTABILITY, AND FITNESS FOR A PARTICULAR PURPOSE. FURTHERMORE,
ORACLE AND ITS AFFILIATES DO NOT REPRESENT THAT ANY CUSTOMARY SECURITY REVIEW HAS BEEN
PERFORMED WITH RESPECT TO ANY SOFTWARE, MATERIAL OR CONTENT CONTAINED OR PRODUCED WITHIN
THIS REPOSITORY. IN ADDITION, AND WITHOUT LIMITING THE FOREGOING, THIRD PARTIES MAY HAVE
POSTED SOFTWARE, MATERIAL OR CONTENT TO THIS REPOSITORY WITHOUT ANY REVIEW. USE AT YOUR
OWN RISK.

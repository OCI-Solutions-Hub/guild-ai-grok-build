# Oracle Cloud Infrastructure for Grok Build

Use Oracle Cloud Infrastructure (OCI) from [Grok Build](https://x.ai/cli), the AI coding agent
formerly called Cursor, in its desktop app and in the terminal:

- **Ask about your cloud.** The OCI plugin gives the agent Oracle's own tools: it runs OCI CLI
  commands with your profile and looks up OCI list prices.
- **Run the agent on models hosted by OCI.** Add OCI Generative AI models (GPT-5.5, GPT-5.2,
  GPT-5.3 Codex, GPT-4.1, gpt-oss-120b, Grok 4.20) to the `grok` model picker. Requests go
  straight to the OCI endpoint of your region.

![The OCI plugin in the Grok Build desktop app: its page, then a price lookup](docs/media/desktop.gif)

| | Terminal (`grok`) | Desktop app |
|---|---|---|
| OCI plugin: tools and skills | Yes | Yes |
| OCI Generative AI models | Yes | No: the app has no setting for an OCI endpoint |

## Install

### The plugin, in the desktop app

You need the Grok Build desktop app and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git ~/.cursor/plugins/local/oci
~/.cursor/plugins/local/oci/scripts/prepare-mcp-servers.sh    # once: downloads the two servers
```

Start the app, or restart it if it was open. The plugin is under **Customize**, **Manage**:

![The plugin's page in the desktop app](docs/images/desktop-plugin.png)

More, including Ubuntu notes: [docs/desktop.md](docs/desktop.md).

### The plugin, in the terminal

You need the [`grok`](https://x.ai/cli) command and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git
cd guild-ai-grok-build

grok plugin install . --trust
scripts/prepare-mcp-servers.sh     # once: downloads the two servers
grok mcp doctor                    # both servers: healthy
```

Without a clone, `grok plugin install OCI-Solutions-Hub/guild-ai-grok-build --trust` installs
the same plugin from GitHub. On Windows the prepare step is
`python scripts\prepare_mcp_servers.py`. More: [docs/plugin.md](docs/plugin.md).

### OCI models, in the terminal

You need the `grok` command, `python3` (3.9 or later) and an OCI Generative AI API key.
From the clone:

```bash
python3 scripts/oci_models.py add --region us-chicago-1   # the region of your API key
export OCI_GENAI_API_KEY=...                               # in your shell profile, not in a file here

grok models                # lists the oci-* models
grok -m oci-gpt-5-5        # or /model oci-gpt-5-5 inside a session
```

An OCI Generative AI API key is not an OCI IAM API key:
[docs/models.md](docs/models.md#the-api-key) says how to get one and which IAM policy it
needs. No xAI sign-in is needed to use these models.

## Use it

Ask in plain words, in the app or in a `grok` session:

- *"What does OCI part number B93113 cost in USD?"*
- *"What does a 2 OCPU, 16 GB E4 Flex machine cost per month?"*
- *"List the compute instances in compartment X."*
- *"Which regions is my tenancy subscribed to?"*

![A price lookup in the desktop app](docs/images/desktop-chat.png)

In the terminal, from adding the models to an answer from a model hosted on OCI
([the same as a video](docs/media/terminal.mp4)):

![The terminal: models added, plugin installed, a price lookup by an OCI-hosted model](docs/media/terminal.gif)

Prices need no credentials. Questions about your tenancy use your OCI CLI profile: the one
named by `OCI_CONFIG_PROFILE`, or `DEFAULT`. The plugin's skill tells the agent to read
freely, and to show you the command and wait for a yes before anything that creates, changes
or deletes.

## What is in the plugin

| Part | What it does | Credentials |
|---|---|---|
| MCP server `oci-pricing` | Looks up OCI list prices by part number or name | none |
| MCP server `oci-api` | Runs OCI CLI commands and reads their help | your OCI CLI profile |
| Skill `oci-cloud` | How to use both servers: read first, ask before any change | |
| Skill `oci-genai-models` | Adds, moves and repairs the OCI models | |

Both servers are Oracle's, from [oracle/mcp](https://github.com/oracle/mcp), each pinned to
one version. `oci-api` acts with your own OCI permissions; Grok Build's own permission
prompts apply as well. If you run Grok Build with `--sandbox`, the servers need a sandbox
profile: [docs/plugin.md](docs/plugin.md#with-a-sandbox).

### What the plugin connects to

Stated in full, because a plugin runs on your machine:

| What | Connects to | With |
|---|---|---|
| `uvx`, first start of each server | PyPI, to download the two pinned Oracle packages | nothing |
| `oci-pricing` | Oracle's public price list, `apexapps.oracle.com` | nothing |
| `oci-api` | The OCI API endpoints your commands address, through the OCI CLI | your OCI CLI profile |


The plugin has no hooks, runs nothing at install time and sends no telemetry. `oci-api` runs
`oci` commands and nothing else, and keeps an audit log of them in `~/.oci-api-mcp-server/`.

## The OCI models

| Name in Grok Build | OCI model | Protocol |
|---|---|---|
| `oci-gpt-5-5` | `openai.gpt-5.5` | Responses |
| `oci-gpt-5-2` | `openai.gpt-5.2` | Responses |
| `oci-gpt-5-3-codex` | `openai.gpt-5.3-codex` | Responses |
| `oci-gpt-4-1` | `openai.gpt-4.1` | Chat Completions |
| `oci-gpt-oss-120b` | `openai.gpt-oss-120b` | Chat Completions |
| `oci-grok-4-20` | `xai.grok-4.20-0309-non-reasoning` | Chat Completions |


Each of them wrote a file and ran a command through the real CLI. The installer changes only
the tables it owns in `~/.grok/config.toml`, keeps the previous file as `config.toml.bak`, and
puts it back if `grok` cannot load the result; `remove` takes the models out and `show` prints
the tables. Gemini, Llama and Cohere models do not work with Grok Build on this endpoint
today: [docs/models.md](docs/models.md) has the reasons, and how to add a model of your own.

## Where it has been run

| | macOS | Ubuntu 24.04 | Windows |
|---|---|---|---|
| Plugin in the terminal | Yes | Yes | `oci-pricing` works; Oracle's `oci-api` server does not start on Windows |
| OCI models in the terminal | Yes | Yes | The installer works; no model session was run |
| Plugin in the desktop app | Not run | Yes | Not run |

With Grok Build CLI 1.0.112 and desktop app 3.35.4, against `us-chicago-1`, in December 2026.
On Ubuntu, `grok --sandbox` needs a change by an administrator first:
[docs/plugin.md](docs/plugin.md#on-ubuntu). Windows: [docs/plugin.md](docs/plugin.md#on-windows).

## Limits

- **OCI models in the desktop app.** Its own-key list is OpenAI, Anthropic, Google, Azure
  OpenAI and AWS Bedrock, and it sends keys and requests through the vendor's servers: see
  [docs/desktop.md](docs/desktop.md).
- **Marketplaces.** The plugin installs from this repository. It has been submitted to the
  terminal's catalogue
  ([xai-org/plugin-marketplace#2803](https://github.com/xai-org/plugin-marketplace/pull/2803))
  and to the desktop app's marketplace; both are waiting for review and neither lists it yet.
- **What else the CLI sends.** The models were tested with no xAI sign-in and with telemetry
  off, but the CLI's network traffic was not inspected.

## Documentation

| | |
|---|---|
| [docs/models.md](docs/models.md) | The models, the API key and its IAM policy, regions, errors |
| [docs/plugin.md](docs/plugin.md) | The plugin in the terminal: credentials, sandbox, Ubuntu, Windows |
| [docs/desktop.md](docs/desktop.md) | The plugin in the desktop app |
| [docs/testing.md](docs/testing.md) | What is tested and how to run the tests |

## Project

- **Guild:** `ai`
- **Repository:** `guild-ai-grok-build`
- **Owners:** see [.github/CODEOWNERS](.github/CODEOWNERS)
- **Status:** `experimental`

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

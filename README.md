<div align="center">

<img src="docs/images/oracle-logo.png" width="120" alt="Oracle">

# Oracle Cloud Infrastructure for Grok Build

**Bring OCI into Grok Build, the AI coding agent formerly called Cursor.**<br>
Ask about your cloud, price it, and run the agent on models from OCI Generative AI.

[![CI](https://github.com/OCI-Solutions-Hub/guild-ai-grok-build/actions/workflows/ci.yml/badge.svg)](https://github.com/OCI-Solutions-Hub/guild-ai-grok-build/actions/workflows/ci.yml)
[![Platforms](https://github.com/OCI-Solutions-Hub/guild-ai-grok-build/actions/workflows/platforms.yml/badge.svg)](https://github.com/OCI-Solutions-Hub/guild-ai-grok-build/actions/workflows/platforms.yml)
[![License: UPL-1.0](https://img.shields.io/badge/license-UPL--1.0-blue.svg)](LICENSE.txt)

[Quick start](#quick-start) · [What you can ask](#what-you-can-ask) · [How it works](#how-it-works) · [Models](#oci-generative-ai-models) · [FAQ](#faq) · [Guides](#guides)

</div>

https://github.com/user-attachments/assets/bc5512af-3cb0-47be-b4d4-66b7b50a7576

## What you get

| | What it does | Desktop app | Terminal (`grok`) |
|---|---|:---:|:---:|
| **OCI plugin** | Gives the agent Oracle's own tools: it describes and calls OCI API operations with your profile and looks up OCI list prices | Yes | Yes |
| **OCI models** | Adds OCI Generative AI models to the model picker: Grok 4.3 and 4.20, gpt-oss-120b and gpt-oss-20b, and your own models on dedicated AI clusters | No | Yes |

Open source under the UPL, built on Oracle's MCP servers from
[oracle/mcp](https://github.com/oracle/mcp). No hooks, no telemetry.

## Quick start

You need [`uv`](https://docs.astral.sh/uv/) for the plugin. Pick where you use Grok Build.

### Desktop app

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git \
    ~/.cursor/plugins/local/oci
~/.cursor/plugins/local/oci/scripts/prepare-mcp-servers.sh
```

Restart the app. The plugin is under **Customize**, **Manage**, with its two servers and two
skills:

<img src="docs/images/desktop-plugin.png" width="760" alt="The OCI plugin's page in the Grok Build desktop app">

### Terminal

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git
cd guild-ai-grok-build

grok plugin install . --trust
scripts/prepare-mcp-servers.sh
grok mcp doctor
```

`grok mcp doctor` ends with `Found 2 healthy, 0 failing.` On Windows, run
`python scripts\prepare_mcp_servers.py` in place of the `.sh` script.

### OCI Generative AI models, in the terminal

From the same clone, with an
[OCI Generative AI API key](docs/models.md#the-api-key):

```bash
python3 scripts/oci_models.py add --region us-chicago-1   # the region of your API key
export OCI_GENAI_API_KEY=...                               # in your shell profile

grok -m oci-grok-4-3
```

`grok models` lists them; `/model oci-gpt-oss-120b` switches inside a session. No xAI sign-in is
needed, and requests go straight from your machine to the OCI endpoint of your region.

A model of your own on a dedicated AI cluster, an open-weight model you imported for example,
is added by the OCID of its endpoint, under a name you choose:

```bash
python3 scripts/oci_models.py add --region us-chicago-1 \
    --dedicated oci-qwen=ocid1.generativeaiendpoint.oc1.us-chicago-1.<unique part>

grok -m oci-qwen
```

https://github.com/user-attachments/assets/62fd671f-4d8b-45e4-bec9-3c4013bfc3e2

## What you can ask

In the app or in a `grok` session, in plain words:

| Ask | What happens | Needs |
|---|---|---|
| *"What does OCI part number B93113 cost in USD?"* | `oci-pricing` reads Oracle's public price list | nothing |
| *"What does a 2 OCPU, 16 GB E4 Flex machine cost per month?"* | `oci-pricing` finds the parts, the agent does the sum | nothing |
| *"Which regions is my tenancy subscribed to?"* | `oci-sdk` calls a read-only OCI API operation | your OCI CLI profile |
| *"List the compute instances in compartment X."* | `oci-sdk` calls a read-only OCI API operation | your OCI CLI profile |
| *"What do I need to give to create a VCN?"* | `oci-sdk` describes the operation: its parameters and the fields of its request | nothing |
| *"Create a bucket named logs in compartment X."* | The plugin's skill has the agent show you the call and wait for your yes | your OCI CLI profile |

<img src="docs/images/desktop-chat.png" width="760" alt="A price lookup in the Grok Build desktop app">

Questions about your tenancy use the OCI CLI profile named by `OCI_CONFIG_PROFILE`, or
`DEFAULT`. The agent acts with that profile's permissions and nothing more.

## How it works

```mermaid
flowchart LR
    subgraph machine["Your machine"]
        GB["Grok Build<br/>desktop app or grok"]
        subgraph plugin["OCI plugin"]
            SK["Skills<br/>oci-cloud, oci-genai-models"]
            API["oci-sdk<br/>MCP server"]
            PR["oci-pricing<br/>MCP server"]
        end
        GB --> SK
        GB --> API
        GB --> PR
    end
    API -- "OCI Python SDK, your profile" --> TEN["Your OCI tenancy"]
    PR -- "no credentials" --> LIST["Oracle's public price list"]
    GB -. "grok only: your OCI Generative AI key" .-> GENAI["OCI Generative AI<br/>in your region"]
```

| Part | What it does | Credentials |
|---|---|---|
| MCP server `oci-pricing` | Looks up OCI list prices by part number or name | none |
| MCP server `oci-sdk` | Describes OCI API operations, their parameters and request fields, and calls them | your OCI CLI profile |
| Skill `oci-cloud` | Tells the agent how to use both servers: describe an operation before calling it, read first, ask before any change | |
| Skill `oci-genai-models` | Adds, moves and repairs the OCI models | |

Both servers are Oracle's, each pinned to one version, and run on your machine.

<details>
<summary><b>Everything the plugin connects to</b></summary>

| What | Connects to | With |
|---|---|---|
| `uvx`, first start of each server | PyPI, to download the two pinned Oracle packages | nothing |
| `oci-pricing` | Oracle's public price list, `apexapps.oracle.com` | nothing |
| `oci-sdk` | The OCI API endpoints your calls address, through the OCI Python SDK | your OCI CLI profile |

The plugin has no hooks, runs nothing at install time and sends no telemetry. `oci-sdk` calls
OCI API operations through the OCI Python SDK and runs no shell command; it writes the names
of the operations it called to `/tmp/audit.log`.
If you run Grok Build with `--sandbox`, the servers need a sandbox profile:
[docs/plugin.md](docs/plugin.md#with-a-sandbox).

</details>

## OCI Generative AI models

| Name in Grok Build | OCI model |
|---|---|
| `oci-grok-4-3` | `xai.grok-4.3` |
| `oci-grok-4-20` | `xai.grok-4.20-0309-non-reasoning` |
| `oci-grok-4-20-reasoning` | `xai.grok-4.20-0309-reasoning` |
| `oci-gpt-oss-120b` | `openai.gpt-oss-120b` |
| `oci-gpt-oss-20b` | `openai.gpt-oss-20b` |

They are chat models Oracle documents for every tenancy:
[xAI Grok](https://docs.oracle.com/en-us/iaas/Content/generative-ai/xai-models.htm) and
[OpenAI gpt-oss](https://docs.oracle.com/en-us/iaas/Content/generative-ai/openai-models.htm).
Each of them wrote a file, ran a command and used the plugin's tools through the real `grok`
command, time after time. Grok 4.7 and 4.6 are left out because they failed in about half of
the sessions that used the plugin's tools. The installer
changes only its own tables in `~/.grok/config.toml`, keeps the previous file as
`config.toml.bak`, and puts it back if `grok` cannot load the result. Gemini, Llama and Cohere
models do not work with Grok Build on this endpoint today:
[docs/models.md](docs/models.md) has the reasons, and how to add a model of your own.

**Dedicated AI clusters.** The same endpoint serves the models you host yourself. One imported
open-weight model of the Qwen family, on a dedicated AI cluster, wrote a file and ran a
command through the real `grok` command with an OCI Generative AI API key. Other models
depend on their chat template and tool calling:
[what was measured, and how to try yours](docs/models.md#a-model-on-a-dedicated-ai-cluster).

## Where it runs

| | macOS | Ubuntu 24.04 | Windows |
|---|---|---|---|
| Plugin in the terminal: it installs, its skills load and both servers start | Yes | Yes | Yes, once the drive has a `\tmp` folder for `oci-sdk` |
| A model using `oci-pricing` | Yes | Yes | The server works; no model session was run |
| A model using `oci-sdk` | Not run yet | Not run yet | Not run yet |
| OCI models in the terminal | Yes | Yes | The installer works; no model session was run |
| Plugin in the desktop app | Not run yet | Yes, version 0.1.0 | Not run yet |

Run with Grok Build CLI 1.0.112 and desktop app 3.35.4 against `us-chicago-1`, December 2026.
`oci-sdk` is new in version 0.2.0, where it took the place of a server that ran OCI CLI
commands. On the three systems `grok mcp doctor` finds it healthy with its five tools, and
on Ubuntu, called without a model, it described operations and listed OCI's regions with a
real profile; a session in which a model uses it has not been run. The screenshots and recordings on this
page are of version 0.1.0.
Notes for [Ubuntu](docs/plugin.md#on-ubuntu) and [Windows](docs/plugin.md#on-windows).

## FAQ

<details>
<summary><b>Can I use OCI models in the desktop app?</b></summary>

Not today. The app's own-key list is OpenAI, Anthropic, Google, Azure OpenAI and AWS Bedrock,
with no setting for an OCI endpoint, and it sends keys and requests through the vendor's
servers. The OCI plugin works in the app; the OCI models work in the terminal. See
[docs/desktop.md](docs/desktop.md).

</details>

<details>
<summary><b>Can I use an open-weight model on my own dedicated AI cluster?</b></summary>

Yes, in the terminal. Add it by the OCID of the cluster's endpoint with
`python3 scripts/oci_models.py add --dedicated <name>=<endpoint OCID>`; it sits next to the
on-demand models and uses the same API key. It was run with one imported Qwen model; try the
coding task in [docs/models.md](docs/models.md#a-model-on-a-dedicated-ai-cluster) with yours.

</details>

<details>
<summary><b>Where do my prompts and my key go when I use an OCI model?</b></summary>

From `grok` on your machine to the OCI Generative AI endpoint of your region. The key stays
in the environment variable `OCI_GENAI_API_KEY`; the installer never writes it to a file. The models
were tested with no xAI sign-in and with telemetry off; what else the CLI sends was not
inspected.

Oracle's documentation says that xAI hosts the Grok models outside OCI Generative AI:
[xAI Grok Regions and Request Routing](https://docs.oracle.com/en-us/iaas/Content/generative-ai/xai-grok-regions.htm)
says where a request is processed. A model on your own dedicated AI cluster runs in your
tenancy.

</details>

<details>
<summary><b>Can the agent change or delete things in my tenancy?</b></summary>

Only what your OCI CLI profile may do, and the plugin's skill tells the agent to show you the
call and wait for a yes before anything that creates, changes or deletes. Grok Build's own
permission prompts apply as well. Use a profile whose IAM policies fit the work.

</details>

<details>
<summary><b>Is it in the Grok Build marketplaces?</b></summary>

Submitted to both, listed in neither yet: the terminal's catalogue
([xai-org/plugin-marketplace#2803](https://github.com/xai-org/plugin-marketplace/pull/2803))
and the desktop app's marketplace. Until then it installs from this repository, as above.

</details>

<details>
<summary><b>How do I remove it?</b></summary>

```bash
grok plugin uninstall oci               # the plugin, in the terminal
python3 scripts/oci_models.py remove    # the OCI models
rm -rf ~/.cursor/plugins/local/oci      # the plugin, in the desktop app
```

</details>

## Guides

| | |
|---|---|
| [The models](docs/models.md) | The API key and its IAM policy, regions, errors, adding a model |
| [The plugin in the terminal](docs/plugin.md) | Credentials, sandbox, Ubuntu, Windows |
| [The plugin in the desktop app](docs/desktop.md) | Install, sign-in on Ubuntu, what was run |
| [Testing](docs/testing.md) | What is tested and how to run the tests |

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

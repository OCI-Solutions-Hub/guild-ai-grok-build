# The desktop app

Grok Build has two surfaces: the `grok` command in a terminal, and the desktop app (the editor
that was called Cursor). They share less than the name suggests, so this page says what of
this repository reaches each.

| | Terminal (`grok`) | Desktop app |
|---|---|---|
| OCI Generative AI models | Yes. Tested end to end | **No.** The app has no setting for an OCI endpoint |
| MCP servers `oci-api`, `oci-pricing` | Yes. Tested end to end | Yes by design. Not yet run in the app |
| Skills `oci-cloud`, `oci-genai-models` | Yes. Tested end to end | Yes by design. Not yet run in the app |

"Not yet run in the app" means what it says: the desktop manifest
([.cursor-plugin/plugin.json](../.cursor-plugin/plugin.json)) passes the published schema of
the app's plugin format, the servers and skills it points to are the ones tested in the
terminal, and nobody has yet installed the plugin in the app and watched it work.

## Install the plugin in the desktop app

The app loads a plugin from a folder under `~/.cursor/plugins/local/`:

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git ~/.cursor/plugins/local/oci
~/.cursor/plugins/local/oci/scripts/prepare-mcp-servers.sh
```

Restart the app, or run **Developer: Reload Window**, and look under **Customize**. On an
Enterprise plan an administrator has to turn on *Allow local plugin imports* first
(Dashboard, Settings, Marketplace and plugins).

`oci-api` uses the OCI CLI profile named by `OCI_CONFIG_PROFILE`, or `DEFAULT`. An app started
from the Dock does not see variables exported in a shell profile, so without more it uses
`DEFAULT`; start the app from a terminal to give it another profile.

## Why the models do not reach the desktop app

In the terminal, a custom model is a table in `~/.grok/config.toml` with a `base_url`. The
desktop app does not read that file. Its own-key setting (Settings, Models) takes a key for
OpenAI, Anthropic, Google, Azure OpenAI or AWS Bedrock, and its documentation names no way to
point any of them at another endpoint.

Two things to know before looking for a way around that:

- **The app's requests do not go from your machine to the provider.** Its documentation says
  that the key "is sent to the Grok Build backend with every request because all requests are
  routed through Grok Build's servers for final prompt building", and that its Zero Data
  Retention policy does not apply to requests made with your own key. An OCI key used in the
  app would be sent to the vendor with every request, along with the prompts. That is a
  different arrangement from the terminal, where `grok` calls the OCI endpoint itself.
- **Guides on the web describe an "Override OpenAI Base URL" setting** under the OpenAI key.
  The current documentation does not mention it and it was not tested here. If it exists it
  is the only place an OCI endpoint could go, and the point above applies to it in full.

What would make OCI a first-class choice in the app is the vendor adding it to the list next
to AWS Bedrock and Azure OpenAI. That is a partnership request, not something a repository can
do.

## What it takes to finish the desktop side

1. Install the desktop app and sign in, install the plugin as above, and check that both
   servers and both skills appear and that a price lookup works.
2. For a listing in the app's marketplace: the repository has to be public, and is submitted
   at <https://cursor.com/marketplace/publish>, where it is reviewed by hand.

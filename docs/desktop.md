# The desktop app

Grok Build has two surfaces: the `grok` command in a terminal, and the desktop app (the editor
that was called Cursor). They share less than the name suggests, so this page says what of
this repository reaches each.

| | Terminal (`grok`) | Desktop app |
|---|---|---|
| OCI Generative AI models | Yes. Tested end to end | **No.** The app has no setting for an OCI endpoint |
| MCP server `oci-pricing` | Yes. Tested end to end | Yes. Run by hand in the app on Ubuntu 24.04 |
| MCP server `oci-sdk` | It starts and offers its five tools; no model session with them was run yet | Not run in the app yet |
| Skills `oci-cloud`, `oci-genai-models` | Yes. Tested end to end | Yes. Run by hand in the app on Ubuntu 24.04 |

## Install the plugin in the desktop app

The app loads a plugin from a folder under `~/.cursor/plugins/local/`:

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-ai-grok-build.git ~/.cursor/plugins/local/oci
~/.cursor/plugins/local/oci/scripts/prepare-mcp-servers.sh
```

Start the app, or restart it if it was open, and look under **Customize**, **Manage**. On an
Enterprise plan an administrator has to turn on *Allow local plugin imports* first
(Dashboard, Settings, Marketplace and plugins). The account used here needed nothing turned
on.

`oci-sdk` uses the OCI CLI profile named by `OCI_CONFIG_PROFILE`, or `DEFAULT`. An app started
from the Dock does not see variables exported in a shell profile, so without more it uses
`DEFAULT`; start the app from a terminal to give it another profile.

### On Ubuntu

The vendor's `.deb` installs a package that is still called `cursor`; the command that starts
the app is `grok-build`:

```bash
sudo apt install ./cursor_3.35.4_amd64.deb
grok-build
```

The app shows a **Log In** button and nothing else until you are signed in, and it signs in
through the desktop's default browser. Two things went wrong here before it worked:

- **The sign-in page opened as text in an editor.** The desktop's default browser was set to
  an entry that is not a browser. `xdg-settings get default-web-browser` shows what it is,
  and `xdg-settings set default-web-browser firefox_firefox.desktop` sets it to the Firefox
  snap of a stock Ubuntu. Restart the app afterwards.
- **The app stopped waiting.** A sign-in that was finished in the browser about eight minutes
  after **Log In** was pressed did not reach the app. When the browser says you are signed in
  and the app still shows **Log In**, press **Log In** again: the browser then asks for one
  confirmation and the app opens.

## What was run in the app

The desktop app 3.35.4 on Ubuntu 24.04 (x86_64), signed in, with the plugin installed as
described above and no setting of the app changed. By hand, once: the automated tests drive
the `grok` command, not the app.

This was version 0.1.0 of the plugin, whose second server was `oci-api`, Oracle's server that
runs OCI CLI commands. Version 0.2.0 has `oci-sdk` in its place
([plugin.md](plugin.md#describe-then-use)), and the app was not run again with it: what is
said below about `oci-api`, and the screenshot of the plugin's page, are of version 0.1.0.

- **Customize, Manage** lists the plugin as *Oracle Cloud Infrastructure*, by OCI Solutions
  Hub, *Local*, version 0.1.0, with its logo, two MCP servers and two skills: `oci-api`
  (2 tools), `oci-pricing` (3 tools), `oci-cloud` and `oci-genai-models`.

  ![The plugin's page in the desktop app](images/desktop-plugin.png)

- **Try in Chat** on that page starts an agent with the app's own prompt and the app's own
  model. It read both skills, called `oci-pricing` twice and answered with the list price of
  a 1 OCPU, 16 GB E4 Flex machine. The two prices it gave, 0.025 USD per OCPU-hour for
  `B93113` and 0.0015 USD per gigabyte-hour for `B93114`, are what Oracle's price list
  returned for those two part numbers the same day.

  ![A price lookup in the desktop app](images/desktop-price-lookup.png)

- It also called `oci-api` once. The machine had no OCI CLI configuration, and the agent
  reported exactly that. So `oci-api` starts and answers in the app; a command that reaches
  a tenancy from the app was not run.

Two things to know. Right after the first sign-in the app listed the plugin under its bare
name, *Oci*, with no description; after a restart of the app it shows the display name, the
author, the logo and the descriptions, as above. And **Try in Chat** writes the first prompt
itself.

Not run: the app on macOS and on Windows, and the app with `oci-sdk`, with or without an
OCI profile.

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

## What is left on the desktop side

1. The app with version 0.2.0: `oci-sdk` describing an operation, and, with an OCI CLI
   profile, listing something in a tenancy.
2. The app on macOS and on Windows.
3. A listing in the app's marketplace. The plugin was submitted at
   <https://cursor.com/marketplace/publish>, where it is reviewed by hand. It is not listed
   yet.

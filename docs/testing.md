# Testing

Two layers. The first runs on every pull request and needs nothing. The second drives the
real `grok` command against OCI Generative AI and is run by a person, because it needs a
credential and is billed.

| Layer | Command | Needs | Time |
|---|---|---|---|
| Unit | `make ci` | `uv` | seconds |
| Integration | `make integration` | `grok`, `uv`, `OCI_GENAI_API_KEY` | about 5 minutes |

## Unit tests

`tests/test_oci_models.py` covers `scripts/oci_models.py`, the one piece of this repository
that edits a file it does not own. The properties it holds to:

- **It changes only its own tables.** The rest of a configuration parses to exactly the same
  values after `add`, and `add` followed by `remove` gives the file back as it was.
- **It is safe to repeat.** A second `add` changes nothing; another region replaces the
  tables instead of adding a second set.
- **It survives Grok Build rewriting the file.** Grok Build drops comments and appends its own
  tables when it saves a setting, so the script recognises its tables by name and content,
  not by markers.
- **It refuses rather than breaks.** A file that is not valid TOML, a clash with a table
  written by hand, an invalid region or a folder it cannot write to ends with a message, an
  exit code of 1 and the file untouched.
- **It writes carefully.** One rename, the file's own permissions and line endings, a backup,
  a symbolic link followed and not replaced, and no temporary file left behind.
- **It checks its work.** With a stand-in for `grok`: the result is loaded, and the previous
  file comes back when it does not load.
- **It runs on Python 3.9**, which macOS ships and which has no TOML parser.
- **Dedicated models follow the same rules.** A model added with `--dedicated` is kept by the
  next `add` as it is found, removed alone or with the rest, refused when its name, its OCID
  or its region cannot work, and never dropped without being asked for.

`tests/test_repository.py` keeps the parts in agreement: the manifest and the project
version, the pinned MCP servers, the skills and the files they point to, the catalogue's
fields, and the documents (every catalogue model is documented, every link and script named
in a document exists). It also fails when a key, a tenancy identifier or a personal path
appears in any file.

## Integration tests

```bash
export OCI_GENAI_API_KEY=...
make integration
```

They are skipped, with the reason, when `grok` or the key is missing. Each run uses a new,
empty home folder: your own Grok Build, Claude and Cursor settings are not read, nothing of
yours is changed, and the run shows that no xAI sign-in is needed. The agent runs with every
tool call approved, inside Grok Build's sandbox, in a temporary folder.

| Test | What it proves |
|---|---|
| A catalogue model writes a file and runs it (one per model) | The model works as a coding agent through the real CLI: tool calls, a file on disk whose output is 5, and usage reported for that OCI model and no other |
| A known failure still fails the way the documents say (one per row) | [models.md](models.md)'s list of what does not work, with the error text. When OCI or Grok Build fixes one, this test fails and says to move the model to the catalogue |
| The installer adds the models and grok confirms it loads them | `scripts/oci_models.py` with the real `grok` checking its work in a home that has never seen Grok Build: add, add again (nothing to change, even after grok saved settings of its own into the file), another region, remove |
| grok accepts the manifest | `grok plugin validate` |
| grok loads the skills and the servers | After `grok plugin install --trust` of a copy of the repository: enabled, trusted, two skills, two servers |
| Both servers start and offer their tools | `grok mcp doctor` after `scripts/prepare-mcp-servers.sh` |
| An OCI model looks up a price | A real call to `oci-pricing`, and the price in the answer is the one the tool returned |
| Every catalogue model uses the plugin's tools, three times over | The reason Grok 4.7 and 4.6 are not in the catalogue: they passed the coding task and failed about half of these |
| An OCI model reads an operation's description | A real call to `oci-sdk`, without OCI credentials: the parameters of `create_vcn` and the fields of its request |
| Without the sandbox profile the servers are cut off | The reason [plugin.md](plugin.md#with-a-sandbox) exists |
| An OCI model follows the models skill | The agent finds the skill, runs `scripts/oci_models.py show` from the installed plugin and changes no file |
| The SDK server uses the profile named in the environment | `OCI_CONFIG_PROFILE` reaches the server though the plugin passes nothing: a made-up OCI configuration with a key made for the test, which OCI refuses, and a profile that is not in it. No credentials; needs `openssl` |
| An OCI model calls a read-only OCI operation | Only with `GROK_BUILD_TEST_OCI_PROFILE=<profile>`: `list_regions` with that profile |
| A model on a dedicated AI cluster writes a file and runs it | Only with `GROK_BUILD_TEST_DEDICATED_ENDPOINT=<endpoint OCID>`: the installer adds it with `--dedicated`, `grok` lists it, and the coding task is answered by that endpoint and no other. The key must be of the endpoint's tenancy and region |

Where Grok Build's sandbox cannot start (a stock Ubuntu 24.04: see
[plugin.md](plugin.md#on-ubuntu)), the suite runs the same tests without it, skips the one
test that is about the sandbox, and says so in the first lines of its output.
`GROK_BUILD_TEST_SANDBOX=on` or `off` overrides what it finds.

Settings: `OCI_GENAI_REGION` (default `us-chicago-1`), `GROK_BIN` (default: `grok` on the
PATH), `GROK_BUILD_TEST_MODEL` (the model that drives the plugin tests, default
`oci-grok-4-20`).

A run makes about twenty short model sessions. The prompts are fixed and the checks look at
tool calls and files rather than wording, but a model can still take an unexpected path: read
a failure before you rerun it.

Grok Build does not hold a turn until the MCP servers have connected
([plugin.md](plugin.md#install)). A test that needs a server asks again, up to three times,
when the answer is that the server is still connecting and no tool was called; each time is
a warning at the end of the run.

## What no test covers

- The desktop app. Its manifest is checked against the published schema's rules in the unit
  tests, and the plugin was run in the app by hand, once, on Ubuntu 24.04: see
  [desktop.md](desktop.md#what-was-run-in-the-app). No test drives the app.
- A model session on Windows, and Linux distributions other than Ubuntu 24.04. The pipeline
  ([platforms.yml](../.github/workflows/platforms.yml)) runs, on Ubuntu, macOS and Windows,
  the unit tests and the integration tests that need Grok Build and no key: the installer
  with `grok` checking its work, and the plugin's manifest, skills and MCP servers. The tests
  in which a model works have run on macOS and on Ubuntu, there without Grok Build's sandbox,
  for the reason above.
- A command that changes an OCI resource: the tests only read.
- Installing the plugin straight from GitHub (`grok plugin install owner/repo`); the tests
  install from a copy of the working tree.

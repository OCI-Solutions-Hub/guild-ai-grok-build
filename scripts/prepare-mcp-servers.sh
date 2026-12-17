#!/usr/bin/env bash
# Prepares this machine for the plugin's MCP servers. Run it once, and again after an update.
#
#   scripts/prepare-mcp-servers.sh
#
# 1. Downloads the servers of .mcp.json. Grok Build gives a server 30 seconds to start, and
#    the first start of the OCI API server downloads about 65 MB, so on a slow connection the
#    first session would report it as timed out.
# 2. Creates the OCI API server's audit log folder, private to you. The server refuses a
#    folder that others can read, which is what a sandbox profile creates when the folder
#    does not exist yet.
# 3. Prints the sandbox profile the servers need, for those who run Grok Build with --sandbox.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
command -v uvx >/dev/null || { echo "uvx is not on the PATH: install uv (https://docs.astral.sh/uv/)" >&2; exit 2; }
command -v python3 >/dev/null || { echo "python3 is not on the PATH" >&2; exit 2; }

packages="$(python3 - "$here/../.mcp.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    servers = json.load(file)["mcpServers"]
for server in servers.values():
    if server.get("command") == "uvx":
        print(server["args"][0])
PY
)"

for package in $packages; do
  echo "==> downloading $package"
  # Builds the package's environment and runs nothing of the server.
  uvx --from "$package" python -c "pass"
done

audit="${OCI_API_MCP_AUDIT_LOG_DIR:-$HOME/.oci-api-mcp-server}"
mkdir -p "$audit"
chmod 700 "$audit"
echo "==> audit log folder: $audit"

cat <<PROFILE

Done. Check the servers with: grok mcp doctor

If you run Grok Build with --sandbox, the servers also need to write to these folders.
Add this profile to ~/.grok/sandbox.toml and start with: grok --sandbox oci

[profiles.oci]
extends = "workspace"
read_write = ["$(uv cache dir)", "$(uv tool dir)", "$audit"]
PROFILE

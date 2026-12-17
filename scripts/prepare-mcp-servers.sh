#!/usr/bin/env bash
# Prepares this machine for the plugin's MCP servers. Run it once, and again after an update.
#
#   scripts/prepare-mcp-servers.sh
#
# It downloads the servers of .mcp.json ahead of Grok Build's 30-second start limit, creates
# the OCI API server's audit log folder private to you, and prints the sandbox profile the
# servers need. The work is in prepare_mcp_servers.py, which also runs on Windows; this is the
# short name for it.
set -euo pipefail

command -v python3 >/dev/null || { echo "python3 is not on the PATH" >&2; exit 2; }
exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/prepare_mcp_servers.py" "$@"

#!/usr/bin/env python3
"""Prepares this machine for the plugin's MCP servers. Run it once, and again after an update.

    scripts/prepare-mcp-servers.sh                (macOS, Linux)
    python scripts\\prepare_mcp_servers.py         (Windows)

1. Downloads the servers of .mcp.json. Grok Build gives a server 30 seconds to start, and the
   first start of the OCI API server downloads about 65 MB, so on a slow connection the first
   session would report it as timed out.
2. Creates the OCI API server's audit log folder, private to you. The server refuses a folder
   that others can read, which is what a sandbox profile creates when the folder does not
   exist yet.
3. Prints the sandbox profile the servers need, for those who run Grok Build with --sandbox.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent


def packages() -> list[str]:
    """The packages that .mcp.json starts with uvx, each with its pinned version."""
    servers = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    return [server["args"][0] for server in servers.values() if server.get("command") == "uvx"]


def audit_folder() -> Path:
    named = os.environ.get("OCI_API_MCP_AUDIT_LOG_DIR")
    return Path(named) if named else Path.home() / ".oci-api-mcp-server"


def uv_folder(uv: str, which: str) -> str:
    return subprocess.run([uv, which, "dir"], check=True, capture_output=True, text=True).stdout.strip()


def main() -> int:
    uv, uvx = shutil.which("uv"), shutil.which("uvx")
    if not uv or not uvx:
        print("uv and uvx are not on the PATH: install uv (https://docs.astral.sh/uv/)", file=sys.stderr)
        return 2

    for package in packages():
        print(f"==> downloading {package}", flush=True)
        # Builds the package's environment and runs nothing of the server.
        downloaded = subprocess.run([uvx, "--from", package, "python", "-c", "pass"], check=False)
        if downloaded.returncode != 0:
            print(f"could not download {package}", file=sys.stderr)
            return downloaded.returncode

    audit = audit_folder()
    audit.mkdir(parents=True, exist_ok=True)
    audit.chmod(0o700)
    print(f"==> audit log folder: {audit}")

    # json.dumps writes a path the way a TOML string needs it, backslashes of Windows included.
    folders = ", ".join(json.dumps(folder) for folder in (uv_folder(uv, "cache"), uv_folder(uv, "tool"), str(audit)))
    print(
        "\nDone. Check the servers with: grok mcp doctor\n\n"
        "If you run Grok Build with --sandbox, the servers also need to write to these folders.\n"
        "Add this profile to ~/.grok/sandbox.toml and start with: grok --sandbox oci\n\n"
        f'[profiles.oci]\nextends = "workspace"\nread_write = [{folders}]'
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

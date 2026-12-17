"""scripts/oci_models.py with the real grok command checking its work, in a home folder that
has never seen Grok Build: no configuration, no sign-in, no key."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts import oci_models

from .conftest import SCRIPTS


def installer(home: Path, grok_binary: str, *arguments: str) -> subprocess.CompletedProcess:
    environment = {"HOME": str(home), "PATH": f"{Path(grok_binary).parent}:/usr/bin:/bin"}
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "oci_models.py"), *arguments], check=False, capture_output=True, text=True, env=environment
    )


def test_the_installer_adds_the_models_and_grok_confirms_it_loads_them(grok_binary, tmp_path):
    config = tmp_path / ".grok" / "config.toml"

    added = installer(tmp_path, grok_binary, "add")
    assert added.returncode == 0, added.stderr
    assert "written, and Grok Build loads it" in added.stdout

    listed = subprocess.run(
        [grok_binary, "models"], check=False, capture_output=True, text=True, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    )
    assert listed.returncode == 0, listed.stderr
    for model in oci_models.catalog_models():
        assert model in listed.stdout

    # grok saved settings of its own into the file while it was checked. The models are still
    # one set, and adding them again finds nothing to do.
    again = installer(tmp_path, grok_binary, "add")
    assert again.returncode == 0, again.stderr
    assert "nothing to change" in again.stdout, config.read_text()

    moved = installer(tmp_path, grok_binary, "add", "--region", "eu-frankfurt-1")
    assert "written, and Grok Build loads it" in moved.stdout, moved.stderr
    assert config.read_text().count("inference.generativeai.") == 1
    assert "eu-frankfurt-1" in config.read_text()

    removed = installer(tmp_path, grok_binary, "remove")
    assert removed.returncode == 0, removed.stderr
    assert "model_providers" not in config.read_text()
    after = subprocess.run(
        [grok_binary, "models"], check=False, capture_output=True, text=True, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    )
    assert after.returncode == 0 and "oci-" not in after.stdout

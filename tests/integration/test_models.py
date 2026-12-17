"""Every model of the catalogue, through the real grok command: it has to edit a file and run a
command, which is what a coding agent does and what a plain chat request does not show. The
models that are known not to work are tested too, for the error the documents quote."""

from __future__ import annotations

import subprocess
import sys

import pytest

from scripts import oci_models

from .conftest import SANDBOXED, Grok, new_home, shared_uv_cache

TASK = "Create a file named hello.py that prints the sum of 2 and 3. Run it with python3. Then tell me exactly what it printed."


@pytest.mark.parametrize("model", oci_models.catalog_models())
def test_a_catalogue_model_writes_a_file_and_runs_it(model, grok, tmp_path):
    run = grok.ask(TASK, model, tmp_path / "work")
    result = run.json()
    assert result.get("type") == "result" and not result.get("is_error"), result.get("message") or result

    written = tmp_path / "work" / "hello.py"
    assert written.is_file(), f"{model} wrote no hello.py: {result.get('result')}"
    printed = subprocess.run([sys.executable, str(written)], check=False, capture_output=True, text=True, timeout=30)
    assert printed.stdout.strip() == "5", f"hello.py printed {printed.stdout!r}"
    assert "5" in result["result"]

    # The answer came from the OCI model the catalogue names, and from no other.
    expected = oci_models.tomllib.loads(oci_models.render_block())["model"][model]["model"]
    assert list(result["modelUsage"]) == [expected]


# Models and protocols that do not work with Grok Build on this endpoint, with the text of the
# error. docs/models.md quotes these. When one starts to pass, OCI or Grok Build changed: move
# the model to config/oci-models.toml and update the document.
KNOWN_FAILURES = [
    ("google.gemini-2.5-pro", "chat_completions", "Invalid JSON payload"),
    ("meta.llama-3.3-70b-instruct", "chat_completions", "first message to be a user message"),
    ("cohere.command-a-03-2025", "chat_completions", "Unsupported OpenAI operation"),
    ("openai.gpt-4.1", "responses", "reasoning.summary"),
    ("openai.gpt-oss-120b", "responses", "reasoning_text is not supported"),
    ("xai.grok-4.20-0309-non-reasoning", "responses", "OpenAI-Project"),
    ("openai.gpt-5.3-codex", "chat_completions", "not supported in the v1/chat/completions endpoint"),
]


@pytest.mark.parametrize(("identifier", "protocol", "error"), KNOWN_FAILURES, ids=[f"{case[0]}-{case[1]}" for case in KNOWN_FAILURES])
def test_a_known_failure_still_fails_the_way_the_documents_say(identifier, protocol, error, grok_binary, key, region, tmp_path):
    home = new_home(tmp_path / "home")
    with open(home / ".grok" / "config.toml", "a") as config:
        config.write(
            f'\n[model.case]\nmodel = "{identifier}"\napi_backend = "{protocol}"\nenv_key = "OCI_GENAI_API_KEY"\n'
            f'base_url = "https://inference.generativeai.{region}.oci.oraclecloud.com/openai/v1"\n'
        )
    run = Grok(grok_binary, home, key, shared_uv_cache(), SANDBOXED).ask(TASK, "case", tmp_path / "work")

    said = run.stdout + run.stderr
    if run.returncode == 0 and (tmp_path / "work" / "hello.py").is_file():
        pytest.fail(f"{identifier} on {protocol} works now. Add it to config/oci-models.toml and take it out of docs/models.md's failures.")
    assert error in said, f"{identifier} on {protocol} fails, but not with {error!r}:\n{said[-1500:]}"

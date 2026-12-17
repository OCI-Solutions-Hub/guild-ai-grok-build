"""Unit tests of scripts/oci_models.py: what it owns in a configuration file, what it leaves
alone, and how it writes. Nothing here needs grok, a network or a credential."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from scripts import oci_models

from .standins import POSIX, bare_environment, standin

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "oci_models.py"

# What a person's configuration can look like before this script touches it.
USER_CONFIG = """\
# my settings
[cli]
auto_update = false

[model_providers.acme]
base_url = "https://llm.acme.example/v1"
env_key = "ACME_KEY"

[model.acme-large]
model = "large"
model_provider = "acme"

[[marketplace.sources]]
name = "Team"
git = "https://github.com/acme/plugins.git"

[mcp_servers.files]
command = "npx"
args = [
  "-y",
  "@modelcontextprotocol/server-filesystem",
]
"""


def block(region: str = "us-chicago-1") -> str:
    return oci_models.render_block(region)


def ours(config: dict) -> dict:
    """The part of a parsed configuration that this script owns."""
    return {
        "provider": config.get("model_providers", {}).get("oci"),
        "models": {name: table for name, table in config.get("model", {}).items() if table.get("model_provider") == "oci"},
    }


def without_ours(config: dict) -> dict:
    """A parsed configuration with the part this script owns taken out."""
    rest = {key: value for key, value in config.items() if key not in ("model", "model_providers")}
    models = {name: table for name, table in config.get("model", {}).items() if table.get("model_provider") != "oci"}
    providers = {name: table for name, table in config.get("model_providers", {}).items() if name != "oci"}
    if models:
        rest["model"] = models
    if providers:
        rest["model_providers"] = providers
    return rest


# --- reading keys and tables ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("dotted", "expected"),
    [
        ("cli", ("cli",)),
        ("model.oci-gpt-oss-120b", ("model", "oci-gpt-oss-120b")),
        ('model."oci-gpt-oss-120b"', ("model", "oci-gpt-oss-120b")),
        ("model.'oci-gpt-oss-120b'", ("model", "oci-gpt-oss-120b")),
        (' model . "a.b" . notice ', ("model", "a.b", "notice")),
        ('model."with \\" quote"', ("model", 'with \\" quote')),
    ],
)
def test_key_path_reads_bare_and_quoted_keys(dotted, expected):
    assert oci_models.key_path(dotted) == expected


@pytest.mark.parametrize("dotted", ['"a", "b"', "a b", "model.", "a..b", ""])
def test_key_path_of_something_that_is_not_a_key_is_empty(dotted):
    assert oci_models.key_path(dotted) == ()


def test_split_tables_keeps_every_line_in_order():
    preamble, tables = oci_models.split_tables(USER_CONFIG)
    assert "".join(preamble) + "".join("".join(table.lines) for table in tables) == USER_CONFIG
    assert preamble == ["# my settings\n"]
    assert [table.path for table in tables] == [
        ("cli",),
        ("model_providers", "acme"),
        ("model", "acme-large"),
        ("marketplace", "sources"),
        ("mcp_servers", "files"),
    ]


def test_a_header_may_carry_a_comment_and_windows_line_endings():
    _, tables = oci_models.split_tables('[model."x"]  # mine\r\nmodel = "y"\r\n')
    assert [table.path for table in tables] == [("model", "x")]
    assert tables[0].lines == ['[model."x"]  # mine\r\n', 'model = "y"\r\n']


def test_an_array_value_is_not_taken_for_a_table():
    _, tables = oci_models.split_tables('[a]\nlist = [\n  "x",\n]\ninline = [1, 2]\n')
    assert [table.path for table in tables] == [("a",)]


# --- what the script owns --------------------------------------------------------------------


def test_a_configuration_without_oci_tables_is_returned_as_it_is():
    assert oci_models.strip_owned(USER_CONFIG) is USER_CONFIG


def test_strip_removes_the_provider_and_the_models_that_use_it():
    stripped = oci_models.strip_owned(oci_models.merge(USER_CONFIG, block()))
    assert stripped == USER_CONFIG


def test_strip_recognises_tables_however_they_are_quoted():
    text = (
        '[model_providers."oci"]\nbase_url = "x"\n\n'
        "[model.'oci-a']\nmodel_provider = 'oci'\n\n"
        '[ model . "oci-b" ]\n  model_provider   =   "oci"   # ours\n\n'
        "[keep]\nx = 1\n"
    )
    assert oci_models.strip_owned(text) == "[keep]\nx = 1\n"


def test_strip_removes_the_sub_tables_of_an_owned_model():
    text = '[model.oci-a]\nmodel_provider = "oci"\n\n[model.oci-a.notice]\ntext = "old"\n\n[keep]\nx = 1\n'
    assert oci_models.strip_owned(text) == "[keep]\nx = 1\n"


def test_strip_removes_models_that_left_the_catalogue():
    """Ownership is by provider, not by name, so a model dropped from a later catalogue does not linger."""
    text = '[model.oci-retired-model]\nmodel = "openai.old"\nmodel_provider = "oci"\n'
    assert oci_models.strip_owned(text) == ""


@pytest.mark.parametrize(
    "table",
    [
        '[model.oci-mine]\nmodel = "x"\nmodel_provider = "acme"\n',  # our prefix, another provider
        '[model.oci-mine]\nmodel = "x"\n# model_provider = "oci"\n',  # commented out
        '[model.oci-mine]\nmodel = "x"\nmodel_provider = "oci-east"\n',  # a provider that starts like ours
        '[model_providers.oci-east]\nbase_url = "x"\n',
        '[model_providers.acme]\nname = "oci"\n',
    ],
)
def test_strip_leaves_what_only_looks_like_ours(table):
    assert oci_models.strip_owned(table) is table


def test_strip_copes_with_the_file_as_grok_rewrites_it():
    """Grok Build drops comments and appends its own tables after ours when it saves a setting."""
    rewritten = (
        "[cli]\nauto_update = false\n\n"
        + block()
        + '\n[marketplace]\ndefault_skills_installs_purged = true\n\n[plugins]\nenabled = ["oci"]\n'
    )
    stripped = oci_models.strip_owned(rewritten)
    assert tomllib.loads(stripped) == {
        "cli": {"auto_update": False},
        "marketplace": {"default_skills_installs_purged": True},
        "plugins": {"enabled": ["oci"]},
    }


# --- the tables to add -------------------------------------------------------------------------


def test_the_block_is_valid_toml_without_comments():
    text = block()
    assert not [line for line in text.splitlines() if line.lstrip().startswith("#")]
    parsed = tomllib.loads(text)
    assert set(parsed) == {"model_providers", "model"}
    assert list(parsed["model"]) == oci_models.catalog_models()


def test_every_model_of_the_block_is_owned_so_that_adding_can_be_undone():
    assert oci_models.strip_owned(block()) == ""


@pytest.mark.parametrize("region", ["us-chicago-1", "eu-frankfurt-1", "ap-sydney-1", "me-riyadh-1", "us-gov-ashburn-1", "uk-london-1"])
def test_the_region_goes_into_the_endpoint_and_nowhere_else(region):
    parsed = tomllib.loads(block(region))
    assert parsed["model_providers"]["oci"]["base_url"] == f"https://inference.generativeai.{region}.oci.oraclecloud.com/openai/v1"
    assert parsed["model"] == tomllib.loads(block())["model"]


@pytest.mark.parametrize(
    "region",
    [
        "",
        "chicago",
        "us-chicago",
        "US-CHICAGO-1",
        "us chicago-1",
        "us-chicago-1 ",
        "../us-chicago-1",
        "us-chicago-1;id",
        "us-chicago-1\n",
        "x.oci.evil.example",
    ],
)
def test_a_region_that_is_not_a_region_is_refused(region):
    with pytest.raises(oci_models.ConfigError, match="not an OCI region"):
        oci_models.render_block(region)


def test_a_catalogue_must_name_the_endpoint_exactly_once(tmp_path):
    catalog = tmp_path / "catalog.toml"
    catalog.write_text('[model_providers.oci]\nbase_url = "https://example.com/v1"\n')
    with pytest.raises(oci_models.ConfigError, match="exactly once, found 0"):
        oci_models.render_block("us-chicago-1", catalog)


# --- merging ---------------------------------------------------------------------------------


def test_merging_into_nothing_gives_the_block():
    assert oci_models.merge("", block()) == block()
    assert oci_models.merge("\n\n", block()) == block()


def test_merging_adds_our_tables_and_changes_nothing_else():
    merged = tomllib.loads(oci_models.merge(USER_CONFIG, block()))
    assert without_ours(merged) == tomllib.loads(USER_CONFIG)
    assert ours(merged) == ours(tomllib.loads(block()))
    assert oci_models.merge(USER_CONFIG, block()).startswith(USER_CONFIG.rstrip("\n"))


def test_merging_twice_is_the_same_as_merging_once():
    once = oci_models.merge(USER_CONFIG, block())
    assert oci_models.merge(once, block()) == once


def test_merging_another_region_replaces_the_tables():
    merged = oci_models.merge(oci_models.merge(USER_CONFIG, block()), block("eu-frankfurt-1"))
    assert merged == oci_models.merge(USER_CONFIG, block("eu-frankfurt-1"))
    assert "us-chicago-1" not in merged


def test_merging_keeps_windows_line_endings():
    windows = USER_CONFIG.replace("\n", "\r\n")
    merged = oci_models.merge(windows, block())
    assert "\n" not in merged.replace("\r\n", "")
    assert tomllib.loads(merged) == tomllib.loads(oci_models.merge(USER_CONFIG, block()))
    assert oci_models.strip_owned(merged) == windows


def test_merging_after_grok_rewrote_the_file_does_not_duplicate():
    rewritten = "[cli]\nauto_update = false\n\n" + block() + '\n[plugins]\nenabled = ["oci"]\n'
    merged = oci_models.merge(rewritten, block())
    parsed = tomllib.loads(merged)  # a duplicate table would not parse
    assert parsed["plugins"] == {"enabled": ["oci"]}
    assert list(parsed["model"]) == oci_models.catalog_models()
    assert merged == rewritten, "the same block again must change nothing, wherever grok put its own tables"


def test_the_tables_keep_their_place_in_the_file():
    """They are replaced where they are, so what Grok Build appended after them stays after them."""
    before = "[cli]\nauto_update = false\n"
    after = '[plugins]\nenabled = ["oci"]\n\n# kept\n[skills]\npaths = []\n'
    merged = oci_models.merge(before + "\n" + block() + "\n" + after, block("eu-frankfurt-1"))
    assert merged == before + "\n" + block("eu-frankfurt-1") + "\n" + after


def test_tables_scattered_through_the_file_are_gathered_where_the_first_one_was():
    scattered = (
        '[model.oci-old]\nmodel = "openai.old"\nmodel_provider = "oci"\n\n'
        "[cli]\nauto_update = false\n\n"
        '[model_providers.oci]\nbase_url = "https://old.example/v1"\n'
    )
    merged = oci_models.merge(scattered, block())
    assert merged == block() + "\n[cli]\nauto_update = false\n\n"
    assert tomllib.loads(merged)["cli"] == {"auto_update": False}


# --- the command line ---------------------------------------------------------------------------


def run(*arguments: str, env: dict | None = None) -> subprocess.CompletedProcess:
    environment = bare_environment()
    environment.update(env or {})
    return subprocess.run([sys.executable, str(SCRIPT), *arguments], check=False, capture_output=True, text=True, env=environment)


def test_add_creates_a_private_file_and_its_folder(tmp_path):
    config = tmp_path / "new" / "folder" / "config.toml"
    done = run("add", "--config", str(config))
    assert done.returncode == 0, done.stderr
    assert config.read_text() == block()
    if POSIX:  # on Windows a file's access comes from its folder, and the home folder is the user's own
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert sorted(path.name for path in config.parent.iterdir()) == ["config.toml"]


def test_add_keeps_the_rest_of_the_file_its_permissions_and_a_backup(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    config.chmod(0o640)
    done = run("add", "--config", str(config), "--region", "eu-frankfurt-1")
    assert done.returncode == 0, done.stderr
    assert "eu-frankfurt-1" in done.stdout
    assert config.read_text() == oci_models.merge(USER_CONFIG, block("eu-frankfurt-1"))
    if POSIX:
        assert stat.S_IMODE(config.stat().st_mode) == 0o640
    assert (tmp_path / "config.toml.bak").read_text() == USER_CONFIG
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml", "config.toml.bak"]


def test_add_twice_changes_nothing_the_second_time(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    run("add", "--config", str(config))
    before = config.stat().st_mtime_ns
    (tmp_path / "config.toml.bak").unlink()
    done = run("add", "--config", str(config))
    assert done.returncode == 0
    assert "nothing to change" in done.stdout
    assert config.stat().st_mtime_ns == before
    assert not (tmp_path / "config.toml.bak").exists()


def test_remove_gives_the_file_back_as_it_was(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    run("add", "--config", str(config))
    done = run("remove", "--config", str(config))
    assert done.returncode == 0, done.stderr
    assert config.read_text() == USER_CONFIG


def test_remove_without_a_file_is_not_an_error(tmp_path):
    config = tmp_path / "config.toml"
    done = run("remove", "--config", str(config))
    assert done.returncode == 0
    assert "nothing to remove" in done.stdout
    assert not config.exists()


def test_show_prints_the_tables_and_writes_nothing(tmp_path):
    done = run("show", "--region", "ap-sydney-1", env={"GROK_HOME": str(tmp_path)})
    assert done.returncode == 0
    assert done.stdout == block("ap-sydney-1")
    assert list(tmp_path.iterdir()) == []


def test_a_file_that_is_not_valid_toml_is_left_alone(tmp_path):
    config = tmp_path / "config.toml"
    broken = "[cli\nauto_update = \n"
    config.write_text(broken)
    done = run("add", "--config", str(config))
    assert done.returncode == 1
    assert "as it is now is not valid TOML" in done.stderr
    assert config.read_text() == broken
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml"]


def test_a_table_of_ours_defined_by_hand_under_another_provider_is_a_refusal_not_a_broken_file(tmp_path):
    """`[model.oci-gpt-oss-120b]` that does not use our provider is not ours to remove, and adding ours
    next to it would define the table twice."""
    config = tmp_path / "config.toml"
    by_hand = '[model.oci-gpt-oss-120b]\nmodel = "something-else"\nbase_url = "https://example.com/v1"\n'
    config.write_text(by_hand)
    done = run("add", "--config", str(config))
    assert done.returncode == 1
    assert "the result is not valid TOML" in done.stderr
    assert config.read_text() == by_hand
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml"]


def test_a_file_that_is_not_text_is_left_alone(tmp_path):
    config = tmp_path / "config.toml"
    config.write_bytes(b'[cli]\nname = "\xff\xfe"\n')
    done = run("add", "--config", str(config))
    assert done.returncode == 1
    assert done.stderr.startswith("error: ") and "is not UTF-8 text" in done.stderr
    assert config.read_bytes() == b'[cli]\nname = "\xff\xfe"\n'


def test_a_symbolic_link_is_followed_not_replaced(tmp_path):
    target = tmp_path / "dotfiles" / "grok.toml"
    target.parent.mkdir()
    target.write_text(USER_CONFIG)
    link = tmp_path / "config.toml"
    try:
        link.symlink_to(target)
    except OSError as error:
        pytest.skip(f"this account may not create symbolic links: {error}")
    done = run("add", "--config", str(link))
    assert done.returncode == 0, done.stderr
    assert link.is_symlink()
    assert target.read_text() == oci_models.merge(USER_CONFIG, block())


def test_an_unknown_region_is_an_error_and_writes_nothing(tmp_path):
    config = tmp_path / "config.toml"
    done = run("add", "--config", str(config), "--region", "mars-1; rm -rf /")
    assert done.returncode == 1
    assert "not an OCI region" in done.stderr
    assert not config.exists()


def test_without_a_home_folder_and_without_a_file_named_it_says_so(tmp_path):
    done = run("add")
    assert done.returncode == 1
    assert done.stderr.startswith("error: ") and "Traceback" not in done.stderr


@pytest.mark.skipif(not POSIX, reason="a folder is made read-only with POSIX permissions")
def test_a_folder_that_cannot_be_written_is_an_error_message_not_a_traceback(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        done = run("add", "--config", str(locked / "config.toml"))
    finally:
        locked.chmod(0o700)
    assert done.returncode == 1
    assert done.stderr.startswith("error: ")
    assert "Traceback" not in done.stderr


# --- a model on a dedicated AI cluster ---------------------------------------------------------

# Made up: the shape of an endpoint's identifier, and too short to be a real one.
ENDPOINT = "ocid1.generativeaiendpoint.oc1.us-chicago-1.amaaaaaaexample"
ELSEWHERE = "ocid1.generativeaiendpoint.oc1.eu-frankfurt-1.amaaaaaaexample"


def test_a_dedicated_model_is_a_table_of_our_provider_that_names_the_endpoint(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    done = run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}", "--dedicated-context-window", "32000")
    assert done.returncode == 0, done.stderr
    assert "oci-qwen" in done.stdout

    parsed = tomllib.loads(config.read_text())
    assert parsed["model"]["oci-qwen"] == {
        "model": ENDPOINT,
        "model_provider": "oci",
        "name": "oci-qwen (OCI dedicated)",
        "api_backend": "chat_completions",
        "context_window": 32000,
    }
    # The catalogue is all there, and the rest of the file is what it was.
    assert set(oci_models.catalog_models()) < set(ours(parsed)["models"])
    assert without_ours(parsed) == tomllib.loads(USER_CONFIG)


def test_adding_again_keeps_the_dedicated_models_and_changes_nothing(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}", "--dedicated", f"oci-llama={ENDPOINT}")
    first = config.read_text()
    for arguments in ([], ["--dedicated", f"oci-qwen={ENDPOINT}"]):
        done = run("add", "--config", str(config), *arguments)
        assert done.returncode == 0, done.stderr
        assert "nothing to change" in done.stdout
        assert config.read_text() == first
    assert list(oci_models.dedicated_models(first)) == ["oci-qwen", "oci-llama"]


def test_naming_a_dedicated_model_again_replaces_it(tmp_path):
    config = tmp_path / "config.toml"
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
    other = ENDPOINT.replace("example", "another")
    done = run("add", "--config", str(config), "--dedicated", f"oci-qwen={other}", "--dedicated-context-window", "64000")
    assert done.returncode == 0, done.stderr
    table = tomllib.loads(config.read_text())["model"]["oci-qwen"]
    assert (table["model"], table["context_window"]) == (other, 64000)


def test_what_a_person_changed_in_a_dedicated_model_survives_the_next_add(tmp_path):
    """Grok Build rewrites the file, and a person may raise the context window: the table is kept
    as it is found, not written again from the defaults."""
    config = tmp_path / "config.toml"
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
    rewritten = (
        config.read_text()
        .replace('name = "oci-qwen (OCI dedicated)"\n', "name = 'My Qwen'\n")
        .replace("[model.oci-qwen]", '[model."oci-qwen"]')
    )
    rewritten += "\n[model.oci-qwen.extra]\nnote = 1\n\n[cli]\nauto_update = false\n"
    config.write_text(rewritten)

    done = run("add", "--config", str(config))
    assert done.returncode == 0, done.stderr
    parsed = tomllib.loads(config.read_text())
    assert parsed["model"]["oci-qwen"]["name"] == "My Qwen"
    assert parsed["model"]["oci-qwen"]["extra"] == {"note": 1}
    assert parsed["cli"] == {"auto_update": False}
    once = config.read_text()
    run("add", "--config", str(config))
    assert config.read_text() == once


def test_removing_one_dedicated_model_leaves_the_others_and_the_catalogue(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
    with_one = config.read_text()
    run("add", "--config", str(config), "--dedicated", f"oci-llama={ENDPOINT}")

    done = run("remove", "--config", str(config), "--dedicated", "oci-llama")
    assert done.returncode == 0, done.stderr
    assert config.read_text() == with_one

    done = run("remove", "--config", str(config))
    assert done.returncode == 0, done.stderr
    assert config.read_text() == USER_CONFIG


def test_removing_a_dedicated_model_that_is_not_there_says_which_are(tmp_path):
    config = tmp_path / "config.toml"
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
    before = config.read_text()
    for name in ("oci-nope", "oci-grok-4-3"):  # the second is there, but it is not a dedicated model
        done = run("remove", "--config", str(config), "--dedicated", name)
        assert done.returncode == 1
        assert name in done.stderr and "oci-qwen" in done.stderr
        assert config.read_text() == before


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("oci-qwen", "NAME=ENDPOINT_OCID"),
        (f"={ENDPOINT}", "NAME=ENDPOINT_OCID"),
        (f"my model={ENDPOINT}", "NAME=ENDPOINT_OCID"),
        (f'a"]\nx=1\n[b={ENDPOINT}', "NAME=ENDPOINT_OCID"),
        ("oci-qwen=xai.grok-4.3", "not the identifier of a Generative AI endpoint"),
        ("oci-qwen=ocid1.generativeaimodel.oc1.us-chicago-1.amaaaaaaexample", "not the identifier of a Generative AI endpoint"),
        (f'oci-qwen={ENDPOINT}"\nenv_key = "X', "not the identifier of a Generative AI endpoint"),
        (f"oci-grok-4-3={ENDPOINT}", "is a model of the catalogue"),
        (f"acme-large={ENDPOINT}", "is not one of ours"),
        (f"oci-qwen={ELSEWHERE}", "--region eu-frankfurt-1"),
    ],
)
def test_a_dedicated_model_that_cannot_work_is_refused_and_nothing_is_written(tmp_path, value, said):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    done = run("add", "--config", str(config), "--dedicated", value)
    assert done.returncode == 1
    assert said in done.stderr
    assert config.read_text() == USER_CONFIG
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml"]


def test_the_same_dedicated_name_twice_is_refused(tmp_path):
    config = tmp_path / "config.toml"
    done = run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}", "--dedicated", f"oci-qwen={ENDPOINT}")
    assert done.returncode == 1
    assert "twice" in done.stderr
    assert not config.exists()


def test_a_context_window_that_is_not_one_is_refused(tmp_path):
    config = tmp_path / "config.toml"
    done = run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}", "--dedicated-context-window", "0")
    assert done.returncode == 1
    assert "context window" in done.stderr
    assert not config.exists()


def test_another_region_is_refused_while_a_dedicated_model_of_this_one_is_there(tmp_path):
    """The provider has one endpoint, so the dedicated model would stop working. It is the
    person's to take out; the script does not drop it for them."""
    config = tmp_path / "config.toml"
    run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
    before = config.read_text()
    done = run("add", "--config", str(config), "--region", "eu-frankfurt-1")
    assert done.returncode == 1
    assert "remove --dedicated oci-qwen" in done.stderr
    assert config.read_text() == before

    # Named again with an endpoint of the new region, it moves with the rest.
    done = run("add", "--config", str(config), "--region", "eu-frankfurt-1", "--dedicated", f"oci-qwen={ELSEWHERE}")
    assert done.returncode == 0, done.stderr
    parsed = tomllib.loads(config.read_text())
    assert parsed["model"]["oci-qwen"]["model"] == ELSEWHERE
    assert "eu-frankfurt-1" in parsed["model_providers"]["oci"]["base_url"]


def test_show_prints_a_dedicated_model_too_and_writes_nothing(tmp_path):
    done = run("show", "--dedicated", f"oci-qwen={ENDPOINT}", env={"GROK_HOME": str(tmp_path)})
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(block())
    assert tomllib.loads(done.stdout)["model"]["oci-qwen"]["model"] == ENDPOINT
    assert list(tmp_path.iterdir()) == []


def test_a_dedicated_model_keeps_windows_line_endings(tmp_path):
    config = tmp_path / "config.toml"
    config.write_bytes(USER_CONFIG.replace("\n", "\r\n").encode())
    for _ in range(2):
        done = run("add", "--config", str(config), "--dedicated", f"oci-qwen={ENDPOINT}")
        assert done.returncode == 0, done.stderr
    written = config.read_bytes().decode()
    assert "\n" not in written.replace("\r\n", "")
    assert tomllib.loads(written)["model"]["oci-qwen"]["model"] == ENDPOINT


# --- checking the result with grok -------------------------------------------------------------


FAKE_GROK = """\
import os, re, sys
from pathlib import Path

config = Path(os.environ["GROK_HOME"]) / "config.toml"
text = config.read_text() if config.exists() else ""
"""


def fake_grok(folder: Path, behaviour: str) -> dict:
    """A stand-in for the grok command, and the environment that makes the script find it."""
    binaries = folder / "bin"
    standin(binaries, "grok", FAKE_GROK + behaviour)
    home = folder / "grok-home"
    home.mkdir()
    return {"PATH": os.pathsep.join([str(binaries), bare_environment()["PATH"]]), "GROK_HOME": str(home)}


# Lists the model tables of the configuration, as `grok models` lists the models.
LISTS_MODELS = 'for name in re.findall(r"^\\[model\\.(.*)\\]$", text, re.MULTILINE):\n    print("  -", name)\n'


def test_the_result_is_checked_with_grok_when_grok_reads_that_file(tmp_path):
    env = fake_grok(tmp_path, 'if sys.argv[1:] != ["models"]:\n    sys.exit(2)\n' + LISTS_MODELS)
    done = run("add", env=env)
    assert done.returncode == 0, done.stderr
    assert "written, and Grok Build loads it" in done.stdout


def test_the_file_is_put_back_when_grok_does_not_load_the_result(tmp_path):
    env = fake_grok(tmp_path, 'if "model_providers.oci" in text:\n    sys.exit("config toml has syntax errors")\n')
    config = Path(env["GROK_HOME"]) / "config.toml"
    config.write_text(USER_CONFIG)
    done = run("add", env=env)
    assert done.returncode == 1
    assert "was put back as it was" in done.stderr
    assert "config toml has syntax errors" in done.stderr
    assert config.read_text() == USER_CONFIG


def test_a_file_that_did_not_exist_is_removed_again_when_grok_does_not_load_the_result(tmp_path):
    env = fake_grok(tmp_path, "if config.exists():\n    sys.exit(1)\n")
    done = run("add", env=env)
    assert done.returncode == 1
    assert not (Path(env["GROK_HOME"]) / "config.toml").exists()


def test_the_file_is_put_back_when_grok_does_not_list_the_models(tmp_path):
    env = fake_grok(tmp_path, 'print("Available models:")\n')
    config = Path(env["GROK_HOME"]) / "config.toml"
    config.write_text(USER_CONFIG)
    done = run("add", env=env)
    assert done.returncode == 1
    assert config.read_text() == USER_CONFIG


def test_grok_is_asked_for_the_dedicated_models_too(tmp_path):
    env = fake_grok(tmp_path, LISTS_MODELS)
    done = run("add", "--dedicated", f"oci-qwen={ENDPOINT}", env=env)
    assert done.returncode == 0, done.stderr
    assert "written, and Grok Build loads it" in done.stdout

    # A grok that does not list it: the file goes back to what it was.
    config = Path(env["GROK_HOME"]) / "config.toml"
    before = config.read_text()
    standin(tmp_path / "bin", "grok", FAKE_GROK + LISTS_MODELS.replace("print(", 'name == "oci-llama" or print('))
    done = run("add", "--dedicated", f"oci-llama={ENDPOINT}", env=env)
    assert done.returncode == 1
    assert "was put back as it was" in done.stderr
    assert config.read_text() == before


def test_a_grok_that_already_fails_does_not_block_the_change(tmp_path):
    """Without a working grok before the change there is nothing to compare the result with."""
    env = fake_grok(tmp_path, "sys.exit(1)\n")
    done = run("add", env=env)
    assert done.returncode == 0, done.stderr
    assert (Path(env["GROK_HOME"]) / "config.toml").read_text() == block()
    assert "not checked with grok, which did not run before the change either" in done.stdout


def test_no_verify_does_not_run_grok(tmp_path):
    env = fake_grok(tmp_path, '(config.parent / "ran").write_text("ran")\n')
    done = run("add", "--no-verify", env=env)
    assert done.returncode == 0, done.stderr
    assert not (Path(env["GROK_HOME"]) / "ran").exists()


def test_another_file_than_groks_own_is_not_checked_with_grok(tmp_path):
    env = fake_grok(tmp_path, '(config.parent / "ran").write_text("ran")\n')
    done = run("add", "--config", str(tmp_path / "elsewhere.toml"), env=env)
    assert done.returncode == 0, done.stderr
    assert not (Path(env["GROK_HOME"]) / "ran").exists()


# --- the oldest Python it promises to run on ------------------------------------------------------


def old_pythons() -> list[list[str]]:
    """Commands that start a Python 3.9: one already on the machine, else one that uv provides."""
    for candidate in ("python3.9", "/usr/bin/python3"):
        path = shutil.which(candidate)
        if path:
            version = subprocess.run([path, "-c", "import sys; print(sys.version_info[:2])"], check=False, capture_output=True, text=True)
            if version.stdout.strip() == "(3, 9)":
                return [[path]]
    if shutil.which("uv"):
        return [["uv", "run", "--no-project", "--python", "3.9", "python"]]
    return []


@pytest.mark.skipif(not old_pythons(), reason="no Python 3.9 on this machine, and no uv to get one")
def test_it_runs_on_python_3_9_which_has_no_tomllib(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(USER_CONFIG)
    environment = {**os.environ, "GROK_HOME": str(tmp_path / "unused")}
    for arguments in (["add", "--config", str(config), "--no-verify"], ["add", "--config", str(config), "--no-verify"], ["show"]):
        done = subprocess.run([*old_pythons()[0], str(SCRIPT), *arguments], check=False, capture_output=True, text=True, env=environment)
        assert done.returncode == 0, done.stderr
    assert config.read_text() == oci_models.merge(USER_CONFIG, block())


@pytest.mark.skipif(not old_pythons(), reason="no Python 3.9 on this machine, and no uv to get one")
def test_dedicated_models_on_python_3_9(tmp_path):
    config = tmp_path / "config.toml"
    environment = {**os.environ, "GROK_HOME": str(tmp_path / "unused")}
    steps = (
        ["add", "--config", str(config), "--no-verify", "--dedicated", f"oci-qwen={ENDPOINT}"],
        ["add", "--config", str(config), "--no-verify"],
        ["remove", "--config", str(config), "--no-verify", "--dedicated", "oci-qwen"],
    )
    for arguments in steps:
        done = subprocess.run([*old_pythons()[0], str(SCRIPT), *arguments], check=False, capture_output=True, text=True, env=environment)
        assert done.returncode == 0, done.stderr
    assert config.read_text() == block()

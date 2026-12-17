---
name: oci-genai-models
description: Add Oracle Cloud Infrastructure (OCI) Generative AI models to Grok Build's model picker, change their region, remove them, or fix one that fails. Use when the user wants Grok Build to run on OCI Generative AI models (Grok, gpt-oss), on a model of their own on an OCI dedicated AI cluster, mentions OCI_GENAI_API_KEY, or gets an API error from a model whose name starts with oci-.
---

# OCI Generative AI models in Grok Build

This is for the `grok` command in a terminal. The desktop app has no setting for an OCI
endpoint: say so if the user asks for the models there, and point to `docs/desktop.md`.

The models are ordinary custom models in `~/.grok/config.toml`. This plugin ships the tested
set and a script that puts it there. The script is `scripts/oci_models.py` at the root of this
plugin, two folders above this file. It needs `python3` and nothing else.

## Add or update the models

1. Ask which OCI region the user's Generative AI API key belongs to. A key works in one
   region only. Default: `us-chicago-1`.
2. Run, from any folder:

   ```sh
   python3 <plugin root>/scripts/oci_models.py add --region <region>
   ```

   It replaces the tables it added before and leaves the rest of the file alone. It keeps the
   previous file as `config.toml.bak`, asks `grok` to load the result and puts the old file
   back if that fails.
3. The key is read from the environment variable `OCI_GENAI_API_KEY`. Tell the user to
   export it in their shell profile. Never write the key into `config.toml`, a file in the
   project or the chat.
4. `grok models` lists the new names. Switch with `/model oci-grok-4-3` or start with
   `grok -m oci-grok-4-3`.

Under `--sandbox workspace`, `read-only` or `strict`, Grok Build cannot write its own
configuration. If the script reports a permission error, give the user the command to run in
a terminal of their own.

To print the tables without changing anything: `python3 <plugin root>/scripts/oci_models.py show --region <region>`.
To take them out: `python3 <plugin root>/scripts/oci_models.py remove`.

## A model on a dedicated AI cluster

A model the user hosts on a dedicated AI cluster (an imported open-weight model, or a base
model) is added by the OCID of the cluster's endpoint. Ask for that OCID; it starts with
`ocid1.generativeaiendpoint.` and names its region. Do not guess one.

```sh
python3 <plugin root>/scripts/oci_models.py add --region <region> --dedicated <name>=<endpoint OCID>
```

- `<name>` is what the model is called in Grok Build, for example `oci-qwen`.
- The endpoint, the on-demand models and the API key must be in the same region; the script
  refuses an OCID of another region and says which `--region` to pass.
- Later `add` commands keep it. `remove --dedicated <name>` takes out that one model.
- If the model's context window is below 128,000 tokens, add `--dedicated-context-window <tokens>`.
- It runs on `chat_completions`. Whether a model works as a coding agent depends on its chat
  template and tool calling: have the user try a small task that edits a file and runs it.
- `404 Authorization failed or requested resource not found`: the OCID is wrong, or the API
  key belongs to another tenancy or region than the endpoint.

## When a model fails

Read `docs/models.md` at the plugin root. It lists the models that were tested, the protocol
each one needs, and the exact error text for each known failure with its fix. The short
version:

- `401`: the key is wrong, belongs to another region, or was created before the IAM policy
  that covers API keys. A new key made after the policy works within a minute.
- `404 Entity with key ... not found`: the model is not offered in that region or tenancy.
- `tool_call_id ... not found in 'tool_calls' of previous message`: Grok 4.7 and 4.6 do this in
  about half of the sessions that use tools. Switch to `oci-grok-4-3` or `oci-grok-4-20`.
- An error that names `reasoning_text` or `OpenAI-Project`: the model is on `responses` and
  must be on `chat_completions`.
- Gemini, Llama and Cohere models do not work with Grok Build through this endpoint today.
  Do not add them; say so.

Do not invent model names. Offer only what `docs/models.md` lists, or what the user has
checked with `scripts/oci_models.py show` and a test prompt.

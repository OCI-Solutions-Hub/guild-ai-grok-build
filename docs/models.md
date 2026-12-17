# OCI Generative AI models in Grok Build

Grok Build accepts any endpoint that speaks OpenAI's Chat Completions or Responses protocol
as a custom model. OCI Generative AI has such an endpoint:

```text
https://inference.generativeai.<region>.oci.oraclecloud.com/openai/v1
```

[config/oci-models.toml](../config/oci-models.toml) is the set of models that was tested on
it, and `scripts/oci_models.py` puts that set into `~/.grok/config.toml`.

Everything below was measured on 17 December 2026 with Grok Build CLI 1.0.112 against
`us-chicago-1`. The integration tests repeat every row, the failures included, so a run of
`make integration` says whether this page is still true.

## Models that work

The test for "works" is a coding task, not a greeting: the model has to create a file, run it
and report the output, through the real `grok` command in a sandbox.

| Name in Grok Build | OCI model | Protocol | Notes |
|---|---|---|---|
| `oci-gpt-5-5` | `openai.gpt-5.5` | `responses` | |
| `oci-gpt-5-2` | `openai.gpt-5.2` | `responses` | Also works on `chat_completions` |
| `oci-gpt-5-3-codex` | `openai.gpt-5.3-codex` | `responses` | Codex models are served on `responses` only |
| `oci-gpt-4-1` | `openai.gpt-4.1` | `chat_completions` | |
| `oci-gpt-oss-120b` | `openai.gpt-oss-120b` | `chat_completions` | |
| `oci-grok-4-20` | `xai.grok-4.20-0309-non-reasoning` | `chat_completions` | |

Which models your key can call depends on your tenancy and region. A model you do not have
answers `404 Entity with key <model> not found`.

## Models and protocols that do not work

| Model | Protocol | Error | Why |
|---|---|---|---|
| Google Gemini (`google.gemini-2.5-pro`, `-flash`) | `chat_completions` | `Invalid JSON payload received. Unknown name "$schema"` | The endpoint passes Grok Build's tool definitions to Gemini as they are, and Gemini rejects JSON Schema keywords in them |
| Meta Llama (`meta.llama-3.3-70b-instruct`, `llama-4-maverick`) | `chat_completions` | `Tool calling for this Llama model requires the first message to be a user message` | Grok Build sends a system message first and always sends its tools; the model answers a plain API call, but not Grok Build |
| Cohere (`cohere.command-a-03-2025`) | `chat_completions` | `Unsupported OpenAI operation` | Cohere models are not served on this endpoint |
| `openai.gpt-4.1` | `responses` | `'reasoning.summary' is not supported` | Grok Build asks for a reasoning summary on `responses`; use `chat_completions` |
| `openai.gpt-oss-120b` | `responses` | `reasoning_text is not supported` | Fails on the second turn, when the reasoning is sent back; use `chat_completions` |
| Grok (`xai.*`) | `responses` | `Non-OpenAI models require 'OpenAI-Project' or 'opc-conversation-store-id' header` | Use `chat_completions` |
| Codex (`openai.gpt-5.3-codex`) | `chat_completions` | `This model is not supported in the v1/chat/completions endpoint. Use the v1/responses endpoint instead.` | Use `responses` |

None of these can be fixed in this repository: the first three need a change in OCI's endpoint
or in Grok Build, whose source is public but takes no outside contributions.

One more thing to know when you write tables by hand: give every model its own `api_backend`.
In testing, two `[model_providers]` entries that shared the endpoint, one for each protocol,
sent every model to `responses`. The catalogue has one provider and names the protocol on
each model.

## The API key

Grok Build sends the key as a bearer token, so it needs an **OCI Generative AI API key**, not
an OCI IAM API key (the one with a key pair in `~/.oci/config`). Oracle's page:
[API Keys](https://docs.oracle.com/en-us/iaas/Content/generative-ai/api-keys.htm).

1. Add the IAM policy that lets API keys call the service, **before** you create the key:

   ```text
   allow any-user to use generative-ai-family in compartment <compartment>
     where ALL {request.principal.type='generativeaiapikey'}
   ```

2. Create the key in the Console under Analytics & AI, Generative AI, API keys, in the region
   you will use. The secret is shown once.
3. Export it as `OCI_GENAI_API_KEY`. Keep it out of `config.toml` and out of any repository.

A key belongs to one region. A key created before the policy existed kept answering `401` in
our tests long after the policy was added; a key created after it worked within a minute. A
wrong key and a key without a policy give the same `401` text, so when in doubt, make a new
key.

## Another region

```bash
python3 scripts/oci_models.py add --region eu-frankfurt-1
```

This replaces the tables added before. Only `us-chicago-1` was tested; the set of models
differs by region.

## Adding a model of your own

1. Add a table to your `~/.grok/config.toml` that uses the provider this repository adds:

   ```toml
   [model.oci-my-model]
   model = "openai.gpt-5.4"        # the OCI model name
   model_provider = "oci"
   name = "GPT-5.4 (OCI)"
   api_backend = "responses"       # or "chat_completions": see the tables above
   context_window = 128000
   ```

2. Try it on a task that uses tools, not on "hello":
   `grok -m oci-my-model -p "Create hello.py that prints 5, run it, tell me the output" --yolo --sandbox workspace`

A model table that says `model_provider = "oci"` belongs to `scripts/oci_models.py`: the next
`add` replaces it with the catalogue. To keep a model, propose it for the catalogue
(`config/oci-models.toml`, a row in the table above and it is covered by the integration
tests automatically), or give it its own `base_url` and `env_key` instead of the provider.

## What was not measured

- **Context windows.** `context_window` tells Grok Build when to compact a long session.
  Except for `oci-gpt-4-1` the catalogue uses 128,000, a safe lower bound and not the models'
  limits. A higher value means later compaction; raise it to the documented window if you
  need the room.
- **Models in other regions.** The endpoint answers in the ten regions tried (with a made-up
  key it refuses with 401, which shows it is there); the models were run in `us-chicago-1`
  only, because an API key belongs to one region.
- **A model session on Windows.** The tests in which a model works ran on macOS (arm64) and
  Ubuntu 24.04 (x86_64). On Windows the installer was run with Grok Build checking its work,
  and nothing was asked of a model.
- **Long sessions, images and sub-agents.** The tests cover file edits, commands and MCP
  tools in short sessions.

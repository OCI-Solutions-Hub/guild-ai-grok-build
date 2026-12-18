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
and report the output, through the real `grok` command in a sandbox. It also has to answer a
question with the plugin's tools three times in a row, because a model can pass the first and
fail the second: see [the models that work some of the time](#models-that-work-some-of-the-time).

| Name in Grok Build | OCI model | Protocol |
|---|---|---|
| `oci-grok-4-3` | `xai.grok-4.3` | `chat_completions` |
| `oci-grok-4-20` | `xai.grok-4.20-0309-non-reasoning` | `chat_completions` |
| `oci-grok-4-20-reasoning` | `xai.grok-4.20-0309-reasoning` | `chat_completions` |
| `oci-gpt-oss-120b` | `openai.gpt-oss-120b` | `chat_completions` |
| `oci-gpt-oss-20b` | `openai.gpt-oss-20b` | `chat_completions` |

They are chat models Oracle's documentation lists for every tenancy and for API keys:
[xAI Grok](https://docs.oracle.com/en-us/iaas/Content/generative-ai/xai-models.htm) and
[OpenAI gpt-oss](https://docs.oracle.com/en-us/iaas/Content/generative-ai/openai-models.htm).
`xai.grok-4.20-multi-agent` is served on `responses` only, and so does not work here: see the
next table.

Which models your key can call depends on your tenancy and region. A model you do not have
answers `404 Entity with key <model> not found`.

## Models and protocols that do not work

| Model | Protocol | Error | Why |
|---|---|---|---|
| Google Gemini (`google.gemini-2.5-pro`, `-flash`) | `chat_completions` | `Invalid JSON payload received. Unknown name "$schema"` | The endpoint passes Grok Build's tool definitions to Gemini as they are, and Gemini rejects JSON Schema keywords in them |
| Meta Llama (`meta.llama-3.3-70b-instruct`, `llama-4-maverick`) | `chat_completions` | `Tool calling for this Llama model requires the first message to be a user message` | Grok Build sends a system message first and always sends its tools; the model answers a plain API call, but not Grok Build |
| Cohere (`cohere.command-a-03-2025`) | `chat_completions` | `Unsupported OpenAI operation` | Cohere models are not served on this endpoint |
| gpt-oss (`openai.gpt-oss-120b`) | `responses` | `reasoning_text is not supported`, or `404 Authorization failed or requested resource not found` | Which one depends on the API key: the first comes on the second turn, when the reasoning is sent back, the other on the first request. Use `chat_completions` |
| Grok (`xai.*`) | `responses` | `Non-OpenAI models require 'OpenAI-Project' or 'opc-conversation-store-id' header` | Use `chat_completions` |

## Models that work some of the time

| Model | What happens | Measured |
|---|---|---|
| Grok 4.7 (`xai.grok-4.7`) | The coding task passes. A question that uses the plugin's tools ends, in some sessions, with `400 Invalid parameter: 'tool_call_id' of 'call-…-1' not found in 'tool_calls' of previous message` | 5 of 8 sessions failed |
| Grok 4.6 (`xai.grok-4.6`) | The same | 4 of 8 sessions failed |

Grok 4.3, Grok 4.20, Grok 4.20 Reasoning and the two gpt-oss models answered the same
question 8 times out of 8. The identifier in the error ends in `-1`, the second tool call of
one turn, which points at tool calls made in parallel; the cause was not established, and
Grok Build has no setting to turn parallel tool calls off. The two models are not in the
catalogue. To try one anyway, add it [by hand](#adding-a-model-of-your-own) on
`chat_completions`.

None of the failures in the table above this section can be fixed in this repository: the first three need a change in OCI's endpoint
or in Grok Build, whose source is public but takes no outside contributions.

One more thing to know when you write tables by hand: give every model its own `api_backend`.
In testing, two `[model_providers]` entries that shared the endpoint, one for each protocol,
sent every model to `responses`. The catalogue has one provider and names the protocol on
each model.

## A model on a dedicated AI cluster

A model you host yourself on a dedicated AI cluster, an open-weight model you imported or a
base model, is served by the same endpoint. Its model name is the OCID of the cluster's
endpoint, which the Console shows under Analytics & AI, Generative AI, Endpoints.

```bash
python3 scripts/oci_models.py add --region us-chicago-1 \
    --dedicated oci-qwen=ocid1.generativeaiendpoint.oc1.us-chicago-1.<unique part>

grok -m oci-qwen
```

- `oci-qwen` is the name you choose for it in Grok Build. Give `--dedicated` once per endpoint.
- The endpoint, the on-demand models and the API key share one region. The script reads the
  region from the OCID and refuses one that differs from `--region`.
- `add` keeps the dedicated models added before, as they are in the file, so a display name or
  a context window you changed by hand stays. Naming one again replaces it.
- `--dedicated-context-window 32000` sets the window of the models named in that command. The
  default is 128,000: lower it if your model's window is smaller, or a long session fails
  where it should have been compacted.
- `python3 scripts/oci_models.py remove --dedicated oci-qwen` takes out that one model, and
  `remove` without it takes out everything the script added.

What was measured, on 17 December 2026 in `us-chicago-1`, with one imported open-weight model
of the Qwen family on a one-unit A100 hosting cluster:

| | Result |
|---|---|
| The coding task through the real `grok` command, `chat_completions` | Works: the file was written, run and its output reported, in three model calls |
| The same on `responses` | `404 Authorization failed or requested resource not found`, with an API key. The script writes `chat_completions` |
| The API key | The key that ran the on-demand models reached the endpoint, in the same tenancy, with nothing added |
| A key of another tenancy | `404 Authorization failed or requested resource not found`: the same answer as a wrong OCID |

One model on one cluster is not every model. Whether yours works with Grok Build depends on
its chat template and its tool calling: the on-demand Llama models in the table above answer
a plain request and still fail here. Try the coding task before you rely on it:
`grok -m oci-qwen -p "Create hello.py that prints 5, run it, tell me the output" --yolo --sandbox workspace`.
`make integration` runs that task for you when `GROK_BUILD_TEST_DEDICATED_ENDPOINT` holds
the OCID: see [testing.md](testing.md#integration-tests).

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
   model = "<vendor.model-name>"   # the OCI model name
   model_provider = "oci"
   name = "My model (OCI)"
   api_backend = "chat_completions"   # or "responses": see the tables above
   context_window = 128000
   ```

2. Try it on a task that uses tools, not on "hello":
   `grok -m oci-my-model -p "Create hello.py that prints 5, run it, tell me the output" --yolo --sandbox workspace`

A model table that says `model_provider = "oci"` belongs to `scripts/oci_models.py`: the next
`add` replaces it with the catalogue, unless its `model` is the OCID of an endpoint
([a dedicated model](#a-model-on-a-dedicated-ai-cluster), which `add` keeps). To keep a model, propose it for the catalogue
(`config/oci-models.toml`, a row in the table above and it is covered by the integration
tests automatically), or give it its own `base_url` and `env_key` instead of the provider.

## What was not measured

- **Context windows.** `context_window` tells Grok Build when to compact a long session.
  The catalogue uses 128,000 for every model, a safe lower bound and not the models'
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

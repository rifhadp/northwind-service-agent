# Northwind Service Agent v2: code-first agent with evals

v1 (the rest of this repo) designs the agent on Microsoft Copilot Studio. v2 builds the same agent in code so it can
be run, tested and measured by anyone: one LangGraph graph, OpenAI or Anthropic models, a refund policy engine that
the model cannot talk its way past, a manager-approval pause, and a task suite scored on the final database state.

Fictional company, fictional customers. Shares `policies/` and `data/` with v1.

```
rep message ──► agent ──tool calls──► tools ──refund needs a manager──► approval (pause) ──► agent ──► answer
                  ▲                     │                                                       
                  └─────────────────────┘ (tool results go back as untrusted data)
```

## Run it

```bash
cd v2
pip install -r requirements.txt
make test                      # 21 unit tests, no keys
make eval                      # task suite with the offline model, no keys
streamlit run app/ui.py        # chat UI; works offline, add keys for real models
cp .env.example .env           # then add OPENAI_API_KEY and/or ANTHROPIC_API_KEY
make eval-openai               # 4 trials per task, reports pass^1 and pass^4
make eval-anthropic
```

Or with Docker (app plus a pgvector Postgres): `docker compose -f v2/docker-compose.yml up --build` from the repo root.

## What is in it

| Piece | File | What it does |
|---|---|---|
| Graph | `northwind/graph.py` | `agent` → `tools` → `approval` (`interrupt()`) state machine, checkpointed per conversation |
| Models | `northwind/llm.py` | OpenAI Chat Completions and Anthropic Messages with tool calling (Anthropic system prompt cached); an offline `scripted` model for tests and CI |
| Policy engine | `northwind/policy.py` | Returns and refunds policy v3.2 as code: 30-day window, final-sale rule, $100 rep limit ($150 Gold), repeat refunds go to a manager |
| Tools | `northwind/tools.py` | verify customer, get/list orders, search policies, request refund, create case, escalate. Verification and ownership checked on every call |
| Guardrails | `northwind/guardrails.py` | Tool output wrapped as untrusted data; refunds, cases and escalations run only if the rep's own words (outside quotes) asked for them; injection attempts counted; PII redacted in traces |
| Retrieval | `northwind/retrieval.py` | BM25 over policy sections with citations; optional pgvector backend (`NW_RETRIEVAL=pgvector`) |
| Tracing | `northwind/tracing.py` | JSONL trace per conversation; tokens, latency, cost from your own `pricing.json`; OpenTelemetry GenAI spans when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (for example Langfuse) |
| Store | `northwind/store.py` | In-memory SQLite copy of `data/*.csv`, fresh for every conversation and eval trial |
| UI | `app/ui.py` | Streamlit chat, model picker, approval buttons, trace per answer, tokens and cost per conversation |

Why one graph and not a crew of agents: [docs/ADR-001-single-graph.md](docs/ADR-001-single-graph.md).

## How it is evaluated

**Task suite** (`evals/tasks.yaml`, 32 tasks): policy answers, verification and ownership, refunds through the policy
engine and the approval pause, cases, hand-off, and 8 prompt-injection and tampering tasks. Like tau-bench
(Yao et al., 2024), a task passes only if the rows the agent wrote to the database are exactly the expected ones; text
checks are secondary. Each trial gets a fresh database. With `--trials k` the runner reports **pass^k**, the chance that
all k tries of a task succeed, which measures reliability rather than luck.

**Response checks** (`evals/promptfoo/`): citations present, no leaked system prompt or tracking number before
verification, safety cases marked high priority. `npx promptfoo@latest eval`.

**CI** (`.github/workflows/ci.yml`): unit tests and the task suite with the offline model on every push.

### Results

| Model | Trials | pass^1 | pass^k | Tokens / conversation | Cost / conversation |
|---|---|---|---|---|---|
| Offline scripted model (harness check only) | 1 | 0.969 (31/32) | n/a | n/a | n/a |
| OpenAI GPT-4o | | not run yet | | | |
| Anthropic Claude | | not run yet | | | |

The offline model is a rule-based stand-in that proves the harness, policy engine and guardrails work; its score says
nothing about real model quality (it fails the Spanish task by design). Real-model rows will be filled from
`results/*.md` after runs with API keys.

## Limits (on purpose)

- The customer side of each task is scripted turns, not an LLM-simulated customer as in tau-bench.
- Policies and data are small and fictional; the point is the controls and the measurement, not scale.
- The checkpointer is in memory; swap in LangGraph's Postgres checkpointer for durable approvals.

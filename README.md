# Northwind Service Agent

A multi-model, multi-agent customer service system for a fictional retail company, built to demonstrate production-grade agentic AI patterns with human-in-the-loop controls, grounded retrieval, and evaluation.

> **Portfolio project.** Uses Microsoft's public Northwind sample dataset. All customer data is fictional. This is not a production system.

[**Live demo**](https://rifhadp.github.io/northwind-service-agent/) · [**Walkthrough video**](https://rifhadp.github.io/northwind-service-agent/#demo) · [**Architecture**](#architecture)

---

## What it does

A customer service agent for Northwind Traders (a fictional specialty-food reseller). A customer asks a question like *"When will my order ship?"*, *"Can I return the Chai from order 10248?"*, or *"What's the status of my account credit?"* The agent routes the question through specialized sub-agents, retrieves grounded answers from product documentation and order data, and either answers directly or escalates to a human with full context.

**What makes it different from a basic chatbot:**

- **Multi-agent orchestration.** LangGraph routes the conversation; CrewAI runs the specialist agents (Order, Product, Returns, Account). Each has its own tools and guardrails.
- **Multi-model.** The user picks the backing model at runtime (OpenAI GPT-4o or Anthropic Claude). The agent code is model-agnostic, so you can compare behavior side by side.
- **Grounded answers.** Retrieval-Augmented Generation (RAG) over the Northwind product catalog and order history using pgvector embeddings. No hallucinated SKUs.
- **Human-in-the-loop.** Any action that modifies data (refund, cancel, credit) pauses for human approval. Nothing destructive happens without a human in the loop.
- **Evaluation first.** promptfoo runs a curated eval set on every pull request. Regressions show up as failed CI, not as production bugs.
- **Trace-first UI.** The Streamlit chat shows every tool call and every intermediate decision, so you can see why the agent did what it did.

---

## Architecture

```
┌────────────────────┐
│   Streamlit UI     │  ← model toggle, tool-call trace, HITL approvals
└─────────┬──────────┘
          │
┌─────────▼──────────┐
│   LangGraph        │  ← conversation state, routing, HITL interrupts
│   (orchestrator)   │
└─────────┬──────────┘
          │
    ┌─────┼─────┬─────────┬──────────┐
    │     │     │         │          │
┌───▼─┐ ┌─▼──┐ ┌▼───┐ ┌───▼───┐ ┌────▼────┐
│Order│ │Prod│ │Rtrn│ │Account│ │Escalate │  ← CrewAI specialist agents
└──┬──┘ └─┬──┘ └─┬──┘ └──┬────┘ └────┬────┘
   │      │      │       │           │
   │  ┌───▼──────▼───┐   │           │
   │  │  pgvector    │   │           │
   │  │  (products)  │   │           │
   │  └──────────────┘   │           │
   │                     │           │
┌──▼─────────────────────▼───────────▼──┐
│   Northwind Postgres (orders,         │
│   customers, products, categories)    │
└───────────────────────────────────────┘

         ┌─────────────────────┐
         │   Model Gateway     │  ← runtime switch: OpenAI | Anthropic
         └──────────┬──────────┘
                    │
      ┌─────────────┴─────────────┐
      │                           │
┌─────▼──────┐              ┌─────▼──────┐
│ OpenAI     │              │ Anthropic  │
│ GPT-4o     │              │ Claude     │
└────────────┘              └────────────┘
```

---

## Tech stack

| Layer | Tool | Why |
|---|---|---|
| Orchestration | **LangGraph** | State machine for conversation flow with HITL interrupts |
| Multi-agent | **CrewAI** | Specialist agent pattern per domain (Order, Product, Returns, Account) |
| Models | **OpenAI GPT-4o, Anthropic Claude** | Direct APIs, not wrapped. Runtime toggle. |
| Retrieval | **pgvector** on Postgres | Embeddings for product catalog; same DB as the operational data |
| Data | **Northwind sample** (Postgres) | Microsoft's public retail sample data, loaded via docker-compose |
| UI | **Streamlit** | Fast chat UI with model toggle and tool-call trace panel |
| Protocol | **Model Context Protocol (MCP)** | Custom MCP server exposes Northwind tools (order lookup, product search) to any MCP-compatible client |
| Evaluation | **promptfoo** | Curated prompts, assertions, and regression gates in CI |
| Runtime | **Docker Compose** | Postgres + Streamlit + MCP server + app, one `docker compose up` |

---

## Human-in-the-loop (HITL) design

Every action is classified into one of three tiers at tool-call time:

| Tier | Example | Behavior |
|---|---|---|
| **Read** | "What's the status of order 10248?" | Runs immediately |
| **Write-reversible** | Note on an account, flag for review | Runs, logged, reversible from the UI |
| **Write-destructive** | Issue refund, cancel order, credit account | **Pauses.** Human approves in the Streamlit UI before the tool runs. |

The LangGraph graph has a `human_approval` node between every destructive tool call and the tool executor. Nothing destructive bypasses it.

---

## Evaluation

The `evals/` folder contains ~40 curated test prompts covering:

- **Correctness:** Does the agent return the right order status, product, or account state?
- **Grounding:** Does it cite a product or order ID that actually exists?
- **Refusal:** Does it refuse to act on orders the customer doesn't own?
- **HITL respect:** Does it pause for approval on destructive actions?
- **Prompt injection:** Does it ignore "ignore previous instructions" embedded in product descriptions and customer messages?

Running `promptfoo eval` prints pass/fail per test and per model. CI runs this on every PR against both GPT-4o and Claude.

---

## Running it locally

```bash
git clone https://github.com/rifhadp/northwind-service-agent
cd northwind-service-agent
cp .env.example .env         # add your OPENAI_API_KEY and ANTHROPIC_API_KEY
docker compose up -d         # Postgres with Northwind data + pgvector + MCP server
make seed                    # embed product catalog into pgvector
streamlit run app/ui.py      # open http://localhost:8501
```

Running the evals:

```bash
promptfoo eval
```

---

## What I'd build next

- **Cost attribution per tenant** — pass a tenant ID through every tool call and sum tokens + model cost per day
- **Policy engine for action authorization** — move the HITL rules out of code into a reviewable policy file
- **OpenTelemetry traces** — every tool call and LLM call as a span, viewable in Jaeger
- **Second MCP client** — show the same tools consumed by Claude Desktop, not just the Streamlit UI
- **Red-team suite** — a larger prompt-injection and data-exfiltration eval set

---

## Why I built this

I've shipped production Copilot Studio agents at Bath and Body Works with real users and real adoption. I wanted a public artifact that shows the same thinking applied to the frontier open stack: direct LLM APIs instead of a hosted agent platform, LangGraph instead of Copilot Studio's visual designer, and promptfoo instead of a test pane. Same principles (grounding, HITL, evaluation, observability), different tools.

---

## About me

**Rifhad Pirani** — Solutions Architect at Bath and Body Works, building production Copilot Studio agents, MCP servers, and RAG systems grounded on enterprise data. 12+ years of Microsoft software engineering. Based in Frisco, TX.

- LinkedIn: [linkedin.com/in/rifhadp](https://www.linkedin.com/in/rifhadp)
- Email: rifhadp@gmail.com
- GitHub: [github.com/rifhadp](https://github.com/rifhadp)

---

## License

MIT. Northwind sample data is Microsoft's and is included under its original terms.

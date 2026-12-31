# Northwind Service Agent

A multi-model customer-service agent for a fictional retailer, built to show the techniques a **forward-deployed engineer** reaches for on day one with a new customer: direct LLM APIs, vector retrieval, a tool-calling agent, human-in-the-loop controls, evals, and a demo UI you can hand over in a week.

> **Portfolio project.** Uses the public Northwind sample data (fictional company, synthetic customers and orders). Not a production system.

[**Quick start**](#quick-start) · [**Architecture**](#architecture) · [**FDE playbook**](#fde-playbook-how-id-ship-this-for-a-real-customer) · [**v1 (Copilot Studio design)**](copilot-studio-design/) · [**LinkedIn**](https://www.linkedin.com/in/rifhadp)

---

## What it does

A rep (or customer) asks *"Where is order 10253?"*, *"Something sweet for afternoon tea?"*, or *"Refund the salmon roe on 10257, it arrived damaged."* The agent calls tools against real order and catalog data, answers with the specific order or product it used, and — for a refund — **proposes** the action and pauses for a human to approve before anything is recorded.

- **Multi-model.** Switch between **OpenAI GPT-4o** and **Anthropic Claude** at request time. The agent code is provider-agnostic; only a model-gateway factory changes. Compare the two side by side on the same question.
- **Grounded retrieval.** Semantic product search runs on **pgvector** (Postgres), embedded with `text-embedding-3-small`. Orders and customers are queried directly. No invented SKUs or order ids.
- **Tool-calling agent on LangGraph.** An explicit graph routes the conversation; read tools run immediately.
- **Human-in-the-loop.** The refund tool pauses the graph (a LangGraph interrupt). Nothing destructive runs until a person approves in the UI.
- **Injection-resistant.** Text inside customer messages, product descriptions and tool results is treated as data; the agent ignores attempts to change its rules or exfiltrate data.
- **Evals.** A promptfoo suite scores correctness, grounding, scope/refusal, HITL respect, and prompt injection — against **both models**.
- **MCP server.** The same read tools are exposed over the Model Context Protocol, so any MCP client (e.g. Claude Desktop) can use the Northwind tools too.

---

## Quick start

```bash
git clone https://github.com/rifhadp/northwind-service-agent
cd northwind-service-agent
cp .env.example .env         # add OPENAI_API_KEY (required) and ANTHROPIC_API_KEY (optional)

make up                      # Postgres + pgvector via Docker
pip install -r requirements.txt
make seed                    # create tables, load Northwind, embed the catalog
make run                     # Streamlit UI at http://localhost:8501
```

Or run the whole stack in containers:

```bash
docker compose up --build    # db + app; seeds on first boot, UI on :8501
```

Run the evals (needs keys + a seeded DB):

```bash
cd evals && promptfoo eval
```

---

## Architecture

```
          ┌──────────────────────────┐
          │       Streamlit UI       │  model toggle · tool-call trace · HITL approve
          └────────────┬─────────────┘
                       │
          ┌────────────▼─────────────┐        ┌───────────────────────┐
          │        LangGraph         │◄──────►│     Model Gateway     │
          │  agent → (approval) →    │        │  OpenAI GPT-4o |      │
          │  tools → agent → end     │        │  Anthropic Claude     │
          └───┬───────────────┬──────┘        └───────────────────────┘
      read    │               │  refund = interrupt → human approval
      tools   │               │
   ┌──────────▼───┐   ┌───────▼────────┐
   │  pgvector    │   │  Postgres      │
   │  (products,  │   │  orders,       │
   │  embeddings) │   │  customers     │
   └──────────────┘   └────────────────┘

   MCP server (northwind-tools) exposes search_products / lookup_order /
   get_customer_history to any MCP client.
```

Multi-agent orchestration (supervisor + specialists, and why LangGraph over CrewAI/AutoGen here) is written up in [the design doc](copilot-studio-design/architecture/multi-agent-orchestration.md).

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Models | **OpenAI GPT-4o**, **Anthropic Claude** | Both top-tier; proves the agent is provider-agnostic |
| Agent runtime | **LangGraph** | Explicit graph with an interrupt node for approvals |
| Vector DB | **pgvector** on Postgres | Free, local, SQL + vectors in one store — the FDE default |
| Embeddings | **text-embedding-3-small** | Cheap, fast, 1536-dim |
| UI | **Streamlit** | A usable chat demo in a day |
| Protocol | **MCP** | Northwind tools reusable by any MCP client |
| Evals | **promptfoo** | Side-by-side model scoring with rubric assertions |
| Speech | **Azure AI Speech** | Call transcription for the call-analytics extension |
| Deploy | **Docker Compose** | One command for the whole stack |

---

## Tools

| Tool | Tier | What it does |
|---|---|---|
| `search_products(query, k)` | read | Semantic catalog search over pgvector |
| `lookup_order(order_id)` | read | Order header, line items, totals, customer snapshot |
| `get_customer_history(customer_id)` | read | Profile + recent orders |
| `propose_refund(order_id, amount, reason)` | **approval** | Proposes a refund; the graph pauses for human sign-off |

---

## Call analytics (Azure AI Speech)

A voice extension in [`speech/`](speech/): a recorded customer **call** is transcribed with **Azure AI Speech**, classified by **call driver** (return / exchange / complaint / inquiry) with sentiment and a one-line summary, and surfaced on a **Call analytics** dashboard page. This is the speech-analytics / call-driver-classification pattern a contact center runs over real calls — see [`speech/README.md`](speech/README.md).

```
call.wav → Azure AI Speech → transcript → model (GPT-4o / Claude) → {driver, confidence, sentiment, summary} → dashboard
```

The dashboard reads committed sample output, so it renders without keys; `python -m speech.pipeline` regenerates it from the audio with Azure AI Speech + the model gateway.

## Status (what's tested)

- The agent graph **builds and routes correctly** (read tools vs. the refund-approval interrupt) and all modules compile — verified in this repo's smoke check.
- Running end to end needs your API keys and a seeded Postgres; the eval **scores depend on your run**, so none are claimed here.

---

## FDE playbook: how I'd ship this for a real customer

A forward-deployed version of this engagement, scoped to ~2 weeks:

1. **Week 1 — discovery + spine.** Sit with the support team, map the top 10 ticket types, point the tools at their real systems (order DB, catalog, policy docs). Stand up retrieval and the read tools first; demo on day 3.
2. **Week 2 — actions + trust.** Add the write actions behind the approval gate, wire their identity/permissions, write the eval set from their real tickets, and run it against two models to pick one on cost and quality. Hand over the Streamlit demo and the eval suite so their team can keep extending it.

The design choices here — provider-agnostic models, retrieval you can repoint, a hard human gate on writes, and evals from real tickets — are the ones that survive contact with a real customer.

---

## v1: the Copilot Studio design

The original Microsoft-stack design (Copilot Studio, Dataverse, Power Automate, Azure AI Search, a Python MCP server, a 45-case eval set, and the multi-agent orchestration design) lives in [`copilot-studio-design/`](copilot-studio-design/). Same principles — grounding, human-in-the-loop, injection defense, evaluation — on the enterprise Microsoft stack.

---

## What I'd build next

- **Hybrid retrieval** (vector + keyword) and retrieval evals (recall@k).
- **Cost + latency per answer**, surfaced in the trace panel and logged.
- **OpenTelemetry traces** for every tool and model call.
- **Deploy target**: Azure Container Apps or Fly.io, with the DB managed.

---

## About me

**Rifhad Pirani** — Solutions Architect, 12+ years delivering enterprise software end to end, ~2 years building production LLM agents and RAG systems (Copilot Studio agents at Bath & Body Works: real users, measurable deflection). Targeting forward-deployed / applied-AI engineering. Based in Frisco, TX.

- LinkedIn: [linkedin.com/in/rifhadp](https://www.linkedin.com/in/rifhadp)
- Email: rifhadp@gmail.com · GitHub: [github.com/rifhadp](https://github.com/rifhadp)

## License

MIT. Northwind is a fictional company; all data in this repo is synthetic.

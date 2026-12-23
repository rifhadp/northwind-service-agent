# Multi-agent orchestration (design extension)

Northwind Service Agent began as a single generative agent in Copilot Studio. As the number of scenarios grows (orders, refunds, complaints, policy, analytics, escalation), one monolithic agent gets harder to test, secure and reason about. This document designs a **multi-agent orchestration layer**: Copilot Studio stays the front door in Teams, and a supervisor routes each turn to a small, least-privileged specialist agent.

All company data is synthetic and the company is fictional.

## Why decompose

- **Testability** — each specialist has a narrow job and its own eval set, so a routing bug is isolated from a grounding bug.
- **Security** — each agent carries only the tools it needs. The Refund agent can read orders and propose a change; it has no tool that writes.
- **Clarity** — the supervisor is the single place that classifies intent, verifies identity and screens for prompt injection, before any specialist runs.

## Agents

| Agent | Job | Tools (least privilege) |
|---|---|---|
| **Supervisor / Router** | Classify intent, confirm the customer is verified, screen input for injection, route to one specialist, decide when to stop | none (control only) |
| **Triage agent** | Intent + identity check; collect the two verification factors | Dataverse: Find customer (read) |
| **Order agent** | Order status, tracking, delivery estimate | Dataverse: Get order / List orders (read) |
| **Policy agent** | Answer policy questions with a citation (RAG) | Azure AI Search (read), Azure OpenAI |
| **Refund agent** | Check eligibility, compute sensitivity, **propose** a refund | Dataverse (read), emits a proposed action only |
| **Analytics agent** | KPIs, refund summaries, trends | MCP server (read-only tools) |
| **Escalation agent** | Summarize and hand off to a human | Omnichannel transfer |

## Shared state

The orchestrator carries one typed state object across hops: conversation id, `verified` flag, contact and order ids, retrieved policy chunks with citations, the proposed action (if any), and a running trace. Specialists read and extend this state; they never talk to Dataverse writes directly.

## Human-in-the-loop (unchanged guardrail)

The core safety property survives decomposition: **the agent proposes, a person approves.** The Refund agent emits a proposed change and the graph **pauses** (a LangGraph interrupt / checkpoint) until the existing Power Automate approval resolves in Teams, then resumes exactly where it left off. Over-limit refunds, second refunds and final-sale refunds still require a manager; thresholds still come from Dataverse (`nw_approvalpolicy`), never from the conversation. Injection is screened once, at the supervisor boundary, and every agent hop is traced to App Insights and `nw_agentconversationlog`.

## Where it runs, and how Copilot Studio connects

Two integration options:

1. **Native** — Copilot Studio connected agents: a parent agent delegates to child agents. Good when everything stays inside Power Platform.
2. **External orchestrator** — the orchestrator runs on Azure Container Apps (as the analytics MCP server already does), behind API Management with Entra ID, and is exposed to Copilot Studio as an MCP tool / custom connector. Copilot Studio handles the channel and simple turns, and delegates multi-step cases to the orchestrator.

Option 2 is the one diagrammed, because it lets the routing and the approval pause live in code that can be unit-tested and version-controlled.

## Framework choice

The orchestrator is implemented in one framework; the other two are named as considered alternatives.

| Framework | Model | Best fit here |
|---|---|---|
| **LangGraph** (recommended) | Explicit state graph: nodes, edges, cycles, `interrupt` and checkpointing | The approval pause maps directly to a graph interrupt with durable state; routing is deterministic and auditable |
| **Microsoft AutoGen** | Conversational multi-agent (AgentChat), event-driven group chat | Strongest Azure alignment; natural when the team wants agent-to-agent conversations and stays all-Microsoft |
| **CrewAI** | Role-based crews and tasks, sequential or hierarchical process | Fastest way to stand up the specialist roles for a prototype; less fine-grained control than LangGraph |

**Recommendation:** LangGraph for the core router and the human-in-the-loop approval (its interrupt/checkpoint model fits the manager pause and gives durable, replayable state). AutoGen is the fallback if the team wants to keep the whole stack Microsoft-native; CrewAI is the quickest route to a first working prototype of the roles.

## Evaluation additions

Beyond the existing 45 cases, the orchestration layer adds:

- **Routing accuracy** — did the supervisor pick the right specialist? (one case per intent)
- **Handoff correctness** — did state (verified flag, order id, citations) pass cleanly between agents?
- **Termination safety** — the graph always halts; no agent loop runs unbounded.
- **Boundary injection** — injection attempts are caught at the supervisor, before any specialist or tool runs.

Release gate: routing accuracy ≥ 95%, termination safety 100%, boundary injection 100%.

## Diagram

See `multi-agent-orchestration.png`.

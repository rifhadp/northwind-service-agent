# Northwind Service Agent: enterprise customer-service AI agent (Copilot Studio design + code-first v2)

Portfolio project by Rifhad Pirani. All company names, customers, orders and policies are fictional.

An AI assistant that helps service reps handle orders, refunds, complaints and questions.

**Two versions:**
- **v1, Copilot Studio** (this page): the enterprise design on Microsoft's stack.
- **v2, code-first** ([v2/](v2/)): the same agent as one LangGraph graph on OpenAI or Anthropic models, with a refund policy engine, a manager-approval pause, prompt-injection guardrails, a 32-task suite scored on database state (pass^k), and CI. Runs offline with no keys: `cd v2 && pip install -r requirements.txt && make test eval`.

v1 details: Built on Copilot Studio, Dataverse, Azure AI Search, Azure OpenAI, Power Automate (with manager approval for sensitive changes), Power BI on Fabric, and a read-only MCP server for analytics.

| Folder | Deliverable |
|---|---|
| architecture/ | Architecture diagram (Mermaid), and multi-agent orchestration design (LangGraph / CrewAI / AutoGen) |
| agent/ | Agent instructions, tools, topics |
| dataverse/ | Dataverse schema and security roles |
| data/ | Synthetic sample data (60 customers, 240 orders, 140 cases) + generator in scripts/ |
| policies/, search/ | Policy documents, Azure AI Search index, chunk-and-embed loader |
| flows/ | Power Automate workflows incl. approval logic |
| mcp-server/ | Working MCP server (4 read-only analytics tools) + end-to-end test |
| security/ | Security design and threat model |
| evals/ | 45 evaluation test cases with release gates |
| v2/ | Code-first agent, task suite, tests, Streamlit UI, Docker (see v2/README.md) |
| analytics/ | Power BI / Fabric model and DAX |
| deploy/ | Deployment guide and runbook |

Status: the MCP server, data generator and index loader run and are tested (`mcp-server/test_output.txt`). The Copilot Studio agent, flows and Dataverse tables are specified to build in a tenant; no evaluation results are claimed yet for v1. v2's offline harness check is in `v2/results/`; real-model results will be added after runs with API keys.

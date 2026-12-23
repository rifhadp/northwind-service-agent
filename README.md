# Northwind Service Agent: enterprise customer-service agent on Microsoft Copilot Studio

Portfolio project by Rifhad Pirani. All company names, customers, orders and policies are fictional.

An AI assistant that helps service reps handle orders, refunds, complaints and questions. Built on Copilot Studio, Dataverse, Azure AI Search, Azure OpenAI, Power Automate (with manager approval for sensitive changes), Power BI on Fabric, and a read-only MCP server for analytics.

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
| analytics/ | Power BI / Fabric model and DAX |
| deploy/ | Deployment guide and runbook |

Status: the MCP server, data generator and index loader run and are tested (`mcp-server/test_output.txt`). The Copilot Studio agent, flows and Dataverse tables are specified to build in a tenant; no evaluation results are claimed yet.

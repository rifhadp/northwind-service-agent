# ADR-001: One LangGraph graph, not a team of agents

Status: accepted, December 2026

## Context

The v1 design note (`architecture/multi-agent-orchestration.md`) proposed a supervisor routing each turn to
specialist agents (order, policy, refund, analytics, escalation), and an early v2 draft used CrewAI crews for
those specialists inside a LangGraph router. Before writing v2 code I looked at what the people who build and
run agents in production recommend:

- Anthropic, "Building effective agents" (Dec 2024): start with the simplest thing that works; add multi-step
  agent patterns only when they clearly improve results, because they cost latency and money and make
  failures harder to trace.
- Cognition, "Don't build multi-agents" (Jun 2025): agents that split one task share context poorly and make
  conflicting decisions; a single thread with full context is more reliable.
- Yao et al., tau-bench (arXiv 2406.12045): a single tool-calling agent in a retail service domain already
  fails often on consistency (pass^k falls as k grows). Reliability, not agent count, is the open problem.

A Northwind conversation is short, sequential and shares one customer, one order and one policy set. There is
no parallel work to split.

## Decision

- One `StateGraph` with three nodes: `agent` (one model call), `tools` (gate + execute), `approval`
  (`interrupt()` until a manager decides). See `northwind/graph.py`.
- The "specialists" become tools with narrow permissions, not agents. Least privilege is enforced in code:
  `request_refund` can only ask the policy engine; only the approval node (or a policy APPROVED outcome)
  writes a refund.
- No CrewAI or AutoGen at runtime. The v1 orchestration doc stays as a record of the earlier design.

## Consequences

- Fewer model calls per turn, one trace to read, and the eval suite measures one thing.
- The approval step is a real pause in the graph (checkpointed by thread), so the same pattern carries over
  to a durable checkpointer (Postgres) without code changes in the nodes.
- If a future workload has truly parallel, separable research (for example a nightly analytics digest), a
  second graph can be added for that job alone.

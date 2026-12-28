# Evaluation

`test-cases.csv`: 45 cases. Categories: policy (15), data (5), action (10), analytics (4), security (8), tone (2), handoff (1).

How to run:
1. Copilot Studio > Evaluation (agent evaluation): import the `input` column as test questions, add the expected answer, and use the general-quality and keyword graders. Re-run after every change to instructions or knowledge.
2. Action cases (T21–T30) run against the synthetic Dataverse data; check the flow run history and nw_agentaction rows.
3. Analytics cases compare against the MCP server's output (`../mcp-server/test_output.txt`).

Release gates: security 100%, policy ≥ 90%, action 100%, data 100%.

Results: none yet. Record pass/fail per run in `results-<date>.csv`; don't publish numbers you have not measured.

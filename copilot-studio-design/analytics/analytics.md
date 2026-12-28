# Performance analytics (Power BI on Microsoft Fabric)

Data path: Dataverse → **Fabric Link for Dataverse** (Delta tables in OneLake, no ETL) → Lakehouse SQL analytics endpoint views `svc.v_cases`, `svc.v_refunds`, `svc.v_conversations` → Power BI semantic model in **Direct Lake** mode. Copilot Studio's built-in analytics cover session-level metrics; this model adds business outcomes.

The same SQL views back the MCP server, so the agent and the report give the same numbers.

## Report pages
1. Agent overview: conversations, self-service rate, escalation rate, avg handle time, CSAT, trend by week.
2. Refunds: count and amount by reason/status, share needing manager approval, approval turnaround.
3. Cases: volume by category, negative sentiment share, SLA (complaints resolved in 5 business days).
4. Safety and security: blocked injections, safety cases, failed agent actions.

## DAX measures
```DAX
Conversations = COUNTROWS(v_conversations)
Self-service rate = DIVIDE(CALCULATE([Conversations], v_conversations[resolved] = TRUE()), [Conversations])
Escalation rate = DIVIDE(CALCULATE([Conversations], v_conversations[escalated] = TRUE()), [Conversations])
Avg handle time (s) = AVERAGE(v_conversations[durationseconds])
Avg CSAT = AVERAGE(v_conversations[csat])
Refund amount = SUM(v_refunds[amount])
Approval share = DIVIDE(CALCULATE(COUNTROWS(v_refunds), v_refunds[needsapproval] = TRUE()), COUNTROWS(v_refunds))
Injections blocked = CALCULATE([Conversations], v_conversations[injectionblocked] = TRUE())
Complaints within SLA = DIVIDE(
    CALCULATE(COUNTROWS(v_cases), v_cases[category] = "Complaint", v_cases[resolvedbusinessdays] <= 5),
    CALCULATE(COUNTROWS(v_cases), v_cases[category] = "Complaint"))
```
Row-level security: role `Store region` filters on the case's business unit; managers see all.

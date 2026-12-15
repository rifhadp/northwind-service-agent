# Custom topics

| Topic | Trigger examples | Steps | Writes? |
|---|---|---|---|
| Verify customer | "verify", "look up customer", any order question when `Global.CustomerVerified` is false | Ask for 2 of: order number, email, billing ZIP, last 4 phone. Call Find customer; compare. Set `Global.CustomerVerified`, `Global.ContactId`. 3 failed tries → escalate. | No |
| Request refund | "refund this order", "item arrived damaged" | Verify → order number → reason → amount → flow `Submit change for approval` → show result (approved now / sent to manager / rejected with policy reason). See `request-refund.yaml`. | Via flow |
| Log complaint | "customer is unhappy", "complaint", negative sentiment | Verify → summary → category → safety check question → flow `Create case` (priority High if safety) → give case number. | Via flow |
| Escalate to human | "manager", "talk to a person", 2 fallbacks in a row, safety keywords | Summarize conversation, transfer to Omnichannel queue `Service Managers` with context variables. | No |
| Order status | "where is my order", "tracking" | Verify → Get order → status, tracking, delivery estimate; if late per policy, offer the late-delivery options. | No |

Generative answers handle open policy questions through the Policies knowledge source.

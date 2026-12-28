# Power Automate workflows

All flows live in the `NorthwindServiceAgent` solution, use connection references (no personal connections) and run as the `NW Agent Service Principal` application user, except the approval step, which is answered by a person.

## 1. NW - Create case from agent
Trigger: "When an agent calls the flow" (Copilot Studio). Inputs: contactId, orderNumber (optional), category, title, description, priority, conversationId.
1. Validate inputs: category is one of the allowed choices; title ≤ 200 chars; strip HTML.
2. Dataverse **Add a new row** → incident (customerid = contact, nw_order, nw_casecategory, nw_createdbyagent = true, nw_conversationid, prioritycode).
3. Dataverse **Add a new row** → nw_agentaction (Create case, sensitivity Low, status Applied).
4. If priority = High: post adaptive card to Teams channel "Service Managers".
5. Respond to agent: caseNumber (ticketnumber), status.
Error handling: Scope "Try" / "Catch" (run after: failed, timed out) → log nw_agentaction status Failed → respond "I couldn't create the case, a supervisor has been notified."

## 2. NW - Submit change for approval (sensitive writes)
Trigger: "When an agent calls the flow". Inputs: actionType (Refund, Update contact, Update order), targetKey, proposedChange (JSON), amount, reason, conversationId. Requester = the signed-in rep (from the agent's user context).
1. Get the order / contact; get prior refunds on the order; get the matching `nw_approvalpolicy` row.
2. Compute **sensitivity** (all rules come from Dataverse config, not from the conversation):
   - Refund: High if amount > tier limit ($100, Gold $150), or order already has a refund, or any line is final sale, or amount > order total (hard reject).
   - Update contact: High for name or loyalty tier; email/phone need the confirmation-code check (Low after the check).
   - Update order: High for anything except address change while status = Placed.
3. Add nw_agentaction (status Proposed, before/after JSON) and, for refunds, nw_refundrequest (status Draft → Pending approval if High).
4. **Low** → apply the change with the service principal, set status Applied, respond "Done".
5. **High** → Approvals connector **Start and wait for an approval** (type: First to respond, assigned to the approver team from the policy row; details include customer, order, amount, reason, policy section and conversation link). The flow responds to the agent right away ("Sent to a manager, ref RFD-…") and continues waiting.
   - Approved → apply change, refund status Approved, notify the rep in Teams.
   - Rejected → status Rejected with the manager's comment, notify the rep.
   - No response in 24 h → reassign to the backup manager; after 48 h → Rejected (timeout).
6. Separation of duties: if the approver is the requester, the flow rejects the response and re-sends.

## 3. NW - Conversation telemetry to Dataverse
Trigger: Copilot Studio "On conversation end" topic calls the flow with topic, resolved, escalated, duration, grounding sources, injection flag, CSAT → upsert nw_agentconversationlog. Feeds Power BI / Fabric.

Reference definition for flow 2: `submit-change-for-approval.definition.json` (Logic Apps workflow-definition schema used by Power Automate). Build it in the designer; use the JSON to check the logic.

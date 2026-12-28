# Dataverse schema: Northwind Retail Service Agent

Solution: `NorthwindServiceAgent` · Publisher prefix: `nw_` · All data is synthetic.

Standard tables are reused where they fit (Contact, Account, Case/incident). Custom tables hold order, refund and agent audit data.

## Entity relationship overview

```
Contact (standard) 1───* nw_order 1───* nw_orderline
   │                        │
   │                        └───* nw_refundrequest *───1 nw_approvalpolicy
   └───* incident (Case) ───* nw_agentaction (audit of every agent write)
                                   nw_agentconversationlog (telemetry, for Power BI / Fabric)
```

## Tables

### Contact (standard, extended)
| Column | Type | Notes |
|---|---|---|
| contactid | Unique identifier | PK |
| fullname, emailaddress1, telephone1 | Text | standard |
| nw_customernumber | Text (20), alternate key | e.g. `CUST-10042`, used by the agent to look up customers |
| nw_loyaltytier | Choice: Standard, Silver, Gold | drives refund auto-approve limits |
| nw_verified | Yes/No | set after identity check in the conversation |

### nw_order (custom)
| Column | Type | Notes |
|---|---|---|
| nw_orderid | Unique identifier | PK |
| nw_ordernumber | Autonumber `ORD-{SEQNUM:6}`, alternate key | |
| nw_customer | Lookup → Contact | required |
| nw_orderdate | Date only | |
| nw_status | Choice: Placed, Shipped, Delivered, Returned, Cancelled | |
| nw_channel | Choice: Online, Store, Phone | |
| nw_total | Currency | |
| nw_trackingnumber | Text (40) | |
| nw_deliverydate | Date only | used for the 30-day return window |

### nw_orderline (custom)
| Column | Type | Notes |
|---|---|---|
| nw_orderlineid | Unique identifier | PK |
| nw_order | Lookup → nw_order | parental, cascade delete |
| nw_sku, nw_productname | Text | |
| nw_quantity | Whole number | |
| nw_unitprice | Currency | |
| nw_finalsale | Yes/No | final-sale items cannot be refunded |

### incident (Case, standard, extended)
| Column | Type | Notes |
|---|---|---|
| title, description, customerid | standard | |
| nw_order | Lookup → nw_order | optional |
| nw_casecategory | Choice: Order status, Refund, Complaint, Product question, Other | |
| nw_sentiment | Choice: Positive, Neutral, Negative | set by the agent from the conversation |
| nw_createdbyagent | Yes/No | true when the case came from the agent flow |
| nw_conversationid | Text (100) | Copilot Studio conversation ID for traceability |

### nw_refundrequest (custom)
| Column | Type | Notes |
|---|---|---|
| nw_refundrequestid | Unique identifier | PK |
| nw_name | Autonumber `RFD-{SEQNUM:6}` | |
| nw_order | Lookup → nw_order | required |
| nw_case | Lookup → incident | |
| nw_amount | Currency | |
| nw_reason | Choice: Damaged, Wrong item, Late delivery, Changed mind, Other | |
| nw_status | Choice: Draft, Pending approval, Approved, Rejected, Paid | only the approval flow can move it past Pending |
| nw_approver | Lookup → systemuser | set by the flow |
| nw_approvalcomment | Multiline text | |
| nw_requestedby | Lookup → systemuser | the service rep in the conversation |

### nw_agentaction (custom, audit)
One row per write the agent proposes. Nothing changes in Dataverse without a row here.
| Column | Type | Notes |
|---|---|---|
| nw_agentactionid | Unique identifier | PK |
| nw_actiontype | Choice: Create case, Update contact, Update order, Refund | |
| nw_targettable, nw_targetid | Text | |
| nw_proposedchange | Multiline text (JSON) | before/after values |
| nw_sensitivity | Choice: Low, High | High → manager approval |
| nw_status | Choice: Proposed, Approved, Rejected, Applied, Failed | |
| nw_requestedby, nw_approvedby | Lookup → systemuser | |
| nw_conversationid | Text | |

### nw_approvalpolicy (custom, configuration)
| Column | Type | Notes |
|---|---|---|
| nw_actiontype | Choice | as above |
| nw_threshold | Currency | e.g. refunds above $100 need approval |
| nw_approverteam | Lookup → team | e.g. "Service Managers" |
| nw_loyaltytier | Choice | optional per-tier limit |

### nw_agentconversationlog (custom, telemetry)
| Column | Type | Notes |
|---|---|---|
| nw_conversationid | Text, alternate key | |
| nw_topic | Text | which topic handled it |
| nw_resolved | Yes/No | answered without a human |
| nw_escalated | Yes/No | |
| nw_durationseconds | Whole number | |
| nw_groundingsources | Multiline text | policy chunks cited |
| nw_injectionblocked | Yes/No | input shield or rule tripped |
| nw_csat | Whole number 1–5 | optional end-of-chat survey |

## Security roles
| Role | Contact | Order | Case | Refund | Agent action |
|---|---|---|---|---|---|
| NW Service Rep | Read (BU), Update own verified | Read (BU) | Create/Read/Update (BU) | Create, Read own | Create, Read own |
| NW Service Manager | Read/Update (BU) | Read/Update (BU) | Full (BU) | Read/Update (BU) | Read/Update (BU) |
| NW Agent Service Principal | Read (Org) | Read (Org) | Create | Create (Draft only) | Create |
| NW Analytics Reader | – | Read | Read | Read | Read |

Column security profile `NW Sensitive Columns` protects `nw_amount` updates and `nw_status` on nw_refundrequest: only the approval flow's service principal and Service Managers can write them.

Sample rows: `../data/*.csv` (synthetic).

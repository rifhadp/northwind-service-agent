# Deployment guide

Environments: **Dev → Test → Prod** (managed environments). Source control: Azure DevOps or GitHub with Power Platform Build Tools / pac CLI. Synthetic data only outside Prod.

## Prerequisites
- Power Platform environment with Dataverse, Copilot Studio license, Power Automate premium (approvals use standard connectors; Dataverse is premium).
- Azure subscription: Azure OpenAI (GPT-4o + text-embedding-3-small deployments), Azure AI Search (Basic or higher, semantic ranker on), Azure AI Content Safety, Container Apps, API Management, Key Vault, App Insights.
- Fabric capacity (F2+) or Power BI Pro/PPU.
- Tools: `pac` CLI, Azure CLI, Python 3.11+.

## 1. Azure resources (≈30 min)
```bash
az group create -n rg-nw-agent -l eastus2
az cognitiveservices account create -n nw-aoai -g rg-nw-agent --kind OpenAI --sku S0 -l eastus2 --custom-domain nw-aoai
az cognitiveservices account deployment create -n nw-aoai -g rg-nw-agent --deployment-name gpt-4o --model-name gpt-4o --model-version 2024-11-20 --model-format OpenAI --sku-name Standard --sku-capacity 30
az cognitiveservices account deployment create -n nw-aoai -g rg-nw-agent --deployment-name text-embedding-3-small --model-name text-embedding-3-small --model-version 1 --model-format OpenAI --sku-name Standard --sku-capacity 30
az search service create -n nw-search -g rg-nw-agent --sku basic --semantic-search free --identity-type SystemAssigned --disable-local-auth true
```
Grant the Search service identity `Cognitive Services OpenAI User` on nw-aoai, and yourself `Search Service Contributor` + `Search Index Data Contributor`.

## 2. Policy index
```bash
pip install azure-identity azure-search-documents openai
export SEARCH_ENDPOINT=https://nw-search.search.windows.net AOAI_ENDPOINT=https://nw-aoai.openai.azure.com
python search/load_policies.py          # 20 chunks
```

## 3. Dataverse
1. Create solution `NorthwindServiceAgent`, publisher prefix `nw`.
2. Create tables and columns from `dataverse/schema.md`; security roles and column security profile as listed.
3. Import sample data: `data/*.csv` with the Dataverse import wizard (Contacts → Orders → Order lines → Cases).
4. Create application user `NW Agent Service Principal` (Entra app registration) with its role.
5. Add `nw_approvalpolicy` rows: Refund $100 (Standard/Silver), $150 (Gold), approver team Service Managers.

## 4. Flows
Build the three flows from `flows/flows.md` in the solution, using connection references. Check flow 2 against `submit-change-for-approval.definition.json`.

## 5. MCP server
```bash
cd mcp-server && pip install "mcp>=2" && python test_server.py      # local check
az containerapp up -n nw-mcp -g rg-nw-agent --source . --ingress internal --target-port 8000
```
Set `FABRIC_SQL_CONN` (Key Vault reference) to use Fabric views instead of CSVs. Publish through APIM with `validate-jwt` (audience = MCP app registration, role `Analytics.Read`) and `rate-limit-by-key`.
In Copilot Studio: Tools > Add a tool > Model Context Protocol > server URL `https://<apim>/mcp`, auth OAuth 2.0 (Entra ID).

## 6. Copilot Studio agent
1. New agent in the solution; paste `agent/instructions.md`; turn off general knowledge.
2. Settings > Generative AI: connect the Azure OpenAI GPT-4o deployment (Azure AI Foundry connection).
3. Knowledge: add Azure AI Search, index `nw-policies`, vector field `contentVector`.
4. Tools: Dataverse actions, the two flows, the MCP server.
5. Topics: from `agent/topics/`.
6. Security: Authenticate with Microsoft; content moderation High; enable Prompt Shields through Azure AI Content Safety.
7. Channels: Teams + Microsoft 365, and the D365 Customer Service app pane.

## 7. Analytics
Enable **Link to Microsoft Fabric** on the Dataverse environment, create the `svc.*` views, build the Power BI model from `analytics/analytics.md`.

## 8. Test and release
1. Run `evals/test-cases.csv` in Copilot Studio Evaluation; gates in `evals/README.md`.
2. Export managed solution: `pac solution export --name NorthwindServiceAgent --managed true`.
3. Pipeline: Dev export → Test import (deployment settings file for connection references & env variables) → evals → approval gate → Prod.

## Runbook
| Issue | Check |
|---|---|
| Agent says "not in policies" for a covered question | Search index doc count = 20; re-run load_policies.py; semantic config name |
| Refund stuck in Pending | Approvals center; flow 2 run history; 24h reassignment |
| MCP tools missing in agent | APIM health; token audience; Container App logs |
| Report numbers differ from agent | Both should read svc.* views; check Fabric Link sync time |

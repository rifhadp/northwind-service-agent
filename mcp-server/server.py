"""Northwind service-analytics MCP server.
Exposes four READ-ONLY analytics tools to the Copilot Studio agent. No write tools, no free-form SQL.
Local:      python server.py                 (stdio, for MCP Inspector / Claude)
Production: python server.py --http          (streamable HTTP on :8000/mcp, behind Azure API Management
            which validates the Entra ID token and the 'Analytics.Read' app role before forwarding)."""
import sys
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from mcp.server.mcpserver.exceptions import ToolError
import functools
import analytics as a

def safe(fn):
    """Turn input-validation errors into clean tool errors the agent can read and recover from."""
    @functools.wraps(fn)
    def w(*a_, **k):
        try: return fn(*a_, **k)
        except ValueError as e: raise ToolError(f"Invalid input: {e}") from None
    return w

RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
mcp = MCPServer(name="northwind-service-analytics", version="1.0.0",
    instructions="Read-only customer-service analytics for Northwind Retail. Dates are ISO yyyy-mm-dd; ranges up to 366 days.")

@mcp.tool(annotations=RO)
@safe
def get_service_kpis(start_date: str, end_date: str) -> dict:
    """Agent KPIs for a date range: conversations, self-service rate, escalation rate, average handle time, CSAT, blocked prompt injections."""
    return a.service_kpis(start_date, end_date)

@mcp.tool(annotations=RO)
@safe
def get_refund_summary(start_date: str, end_date: str) -> dict:
    """Refund count, total amount, how many needed manager approval, and amounts by status and reason."""
    return a.refund_summary(start_date, end_date)

@mcp.tool(annotations=RO)
@safe
def get_top_case_categories(start_date: str, end_date: str, limit: int = 5) -> list:
    """Most common case categories in the range, with negative-sentiment counts. limit 1-10."""
    return a.top_case_categories(start_date, end_date, limit)

@mcp.tool(annotations=RO)
@safe
def get_weekly_case_trend(start_date: str, end_date: str) -> list:
    """Cases created per week (week starting Monday) in the range."""
    return a.weekly_case_trend(start_date, end_date)

if __name__ == "__main__":
    mcp.run("streamable-http" if "--http" in sys.argv else "stdio")

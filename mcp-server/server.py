"""MCP server exposing the Northwind tools to any MCP client (Claude Desktop, etc.).

The same read tools the Streamlit agent uses are published over MCP, so the
Northwind data is reachable from any MCP-compatible client — a common
forward-deployed ask: "can our other assistant use these tools too?"

Run:  python mcp-server/server.py            (stdio)
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.server.mcpserver import MCPServer
from app.tools import search_products as _sp
from app.tools import lookup_order as _lo
from app.tools import get_customer_history as _ch

mcp = MCPServer(name="northwind-tools", version="2.0.0",
                instructions="Read-only Northwind catalog and order tools.")


@mcp.tool()
def search_products(query: str, k: int = 5) -> list:
    """Semantic search over the Northwind product catalog."""
    return _sp.invoke({"query": query, "k": k})


@mcp.tool()
def lookup_order(order_id: int) -> dict:
    """Look up a Northwind order by id: header, items and customer snapshot."""
    return _lo.invoke({"order_id": order_id})


@mcp.tool()
def get_customer_history(customer_id: str) -> dict:
    """Profile and recent orders for a Northwind customer id."""
    return _ch.invoke({"customer_id": customer_id})


if __name__ == "__main__":
    mcp.run("stdio")

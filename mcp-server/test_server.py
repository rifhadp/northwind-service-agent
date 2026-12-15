"""End-to-end test: starts server.py over stdio as an MCP client would, lists tools, calls each."""
import asyncio, json, sys, os
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession

async def main():
    p = StdioServerParameters(command=sys.executable, args=[os.path.join(os.path.dirname(__file__), "server.py")])
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            print("tools:", [t.name for t in tools])
            rng = {"start_date": "2026-09-01", "end_date": "2026-12-31"}
            for t in tools:
                res = await s.call_tool(t.name, rng)
                print(f"\n{t.name} ->", res.content[0].text[:300])
            bad = await s.call_tool("get_service_kpis", {"start_date": "2020-01-01", "end_date": "2026-12-31"})
            print("\nguardrail ->", bad.is_error, bad.content[0].text[:120])
asyncio.run(main())

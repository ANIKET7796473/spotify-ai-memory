from app.mcp_client import get_mcp_tools, call_mcp_tool

print("\n========== MCP AVAILABLE TOOLS ==========")

tools = get_mcp_tools()

for tool in tools:
    print("Tool:", tool["name"])
    print("Description:", tool["description"])


print("\n========== MCP MEMORY SEARCH ==========")

result = call_mcp_tool(
    "search_memories",
    {
        "question": "What are my music preferences?",
        "limit": 3
    }
)

print(result)
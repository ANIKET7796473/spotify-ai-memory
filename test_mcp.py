
import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():

    server_params = StdioServerParameters(
        command=r"C:\Users\kolek\spotify-ai-memory\.venv\Scripts\python.exe",
        args=["-m", "app.mcp_server"],
        cwd=r"C:\Users\kolek\spotify-ai-memory"
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            print("\nTesting save_memory...\n")

            result = await session.call_tool(
                "save_memory",
                {
                    "title": "MCP Integration Test",
                    "content": "This is a test memory created using the MelodyMind MCP server.",
                    "category": "test",
                    "artist": ""
                }
            )

            for item in result.content:
                if item.type == "text":
                    print(item.text)


if __name__ == "__main__":
    asyncio.run(main())

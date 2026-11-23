
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Use the same Python environment running this application
PYTHON_EXECUTABLE = sys.executable


def create_server_params(user_id: int):
    """Create MCP server parameters with trusted user identity."""

    if not user_id:
        raise ValueError("Authenticated user ID is required.")

    server_env = dict(os.environ)
    server_env["MELODY_MIND_USER_ID"] = str(user_id)

    return StdioServerParameters(
        command=PYTHON_EXECUTABLE,
        args=["-m", "app.mcp_server"],
        cwd=str(BASE_DIR),
        env=server_env,
    )


async def _get_mcp_tools(user_id: int):
    """Connect to MCP server and retrieve available tools."""

    server_params = create_server_params(user_id)

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            result = await session.list_tools()

            tools = []

            for tool in result.tools:
                tools.append({
                    "name": tool.name,
                    "description": tool.description or "",
                    "inputSchema": tool.inputSchema,
                })

            return tools


async def _call_mcp_tool(
    tool_name: str,
    arguments: dict,
    user_id: int
):
    """Execute a tool on the MCP server."""

    server_params = create_server_params(user_id)

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            result = await session.call_tool(
                tool_name,
                arguments=arguments
            )

            if result.isError:
                raise RuntimeError(
                    f"MCP tool failed: {tool_name}"
                )

            output = []

            for item in result.content:
                if hasattr(item, "text"):
                    output.append(item.text)

            return "\n".join(output)


def get_mcp_tools(user_id: int):
    """Synchronous wrapper for listing MCP tools."""

    return asyncio.run(_get_mcp_tools(user_id))


def call_mcp_tool(
    tool_name: str,
    arguments: dict,
    user_id: int
):
    """Synchronous wrapper for calling an MCP tool."""

    return asyncio.run(
        _call_mcp_tool(tool_name, arguments, user_id)
    )

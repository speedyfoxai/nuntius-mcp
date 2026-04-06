from __future__ import annotations
import asyncio
import logging
import sys
from mcp.server.fastmcp import FastMCP
from src.config import Config
from src.tools import REGISTRY, get_enabled_tools
from src.tools.mcp_proxy import discover_tools
from src.agent import run_agent_loop

logger = logging.getLogger(__name__)
mcp = FastMCP("nuntius-mcp")

# Configure logging using startup config — log level changes via UI require restart
_startup_config = Config.load()
logging.basicConfig(
    level=getattr(logging, _startup_config.server.log_level.upper(), logging.INFO),
    stream=sys.stderr,  # CRITICAL: stdout is used for MCP JSON-RPC — never log there
)


@mcp.tool()
async def run_agent(
    prompt: str,
    model: str = "",
    enable_all: bool = False,
    tools: list[str] | None = None,
    max_iterations: int = 0,
    system_prompt: str = "",
) -> str:
    """
    Run an Ollama model as an autonomous agent with access to tools.

    Args:
        prompt: The task or question for the agent.
        model: Model alias or raw Ollama model name. Defaults to config default.
        enable_all: Enable every tool. Overrides tools list.
        tools: List of tool names or MCP server prefixes to enable.
               Built-ins: read_file, write_file, edit_file, glob_files, grep_content, bash.
               MCP proxy tools: server__tool_name (e.g. searxng__search, playwright__browser_screenshot).
               Server prefix shorthand: "searxng" enables all searxng__* tools.
        max_iterations: Override max agentic loop iterations (0 = use config).
        system_prompt: Optional system prompt override.
    """
    # Load fresh config on each call — picks up UI changes (mtime-cached, ~0 cost if unchanged)
    cfg = Config.load()
    tools_list = tools if tools is not None else []
    resolved_model = cfg.resolve_model(model)

    # Discover MCP proxy tools and merge into REGISTRY so get_enabled_tools can find them.
    # This runs on every call so newly connected MCP servers are picked up without restart.
    # discover_tools() is fast when servers haven't changed (process spawn is the cost).
    mcp_proxy_tools = await discover_tools()
    for t in mcp_proxy_tools:
        REGISTRY[t.name] = t

    enabled_tools = get_enabled_tools(
        enable_all=enable_all or cfg.tools.enable_all,
        tools_list=tools_list,
        config_allowed=cfg.tools.allowed,
    )

    logger.info(
        "run_agent model=%s tools=%s enable_all=%s",
        resolved_model,
        [t.name for t in enabled_tools],
        enable_all,
    )

    iters = max_iterations if max_iterations > 0 else cfg.server.max_iterations
    timeout_s = iters * 120  # generous per-iteration budget
    try:
        return await asyncio.wait_for(
            run_agent_loop(
                prompt=prompt,
                model=resolved_model,
                enabled_tools=enabled_tools,
                max_iterations=iters,
                system_prompt=system_prompt,
                config=cfg,
            ),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError:
        return f"[Agent timed out after {timeout_s}s]"


def serve():
    mcp.run(transport="stdio")

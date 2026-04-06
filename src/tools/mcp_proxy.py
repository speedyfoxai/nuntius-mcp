from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.config import Config
from src.tools.registry import ToolDef

logger = logging.getLogger(__name__)


def _read_mcp_configs() -> dict[str, dict]:
    """Read MCP server configs from ~/.claude.json and plugin caches.

    Note: Claude Code writes runtime MCP state to ~/.claude.json (merging from
    ~/.claude/settings.json). Changes to settings.json take effect in ~/.claude.json
    after Claude Code restarts — no extra steps needed during normal operation.
    """
    configs: dict[str, dict] = {}

    # 1. Global + project-level configs from ~/.claude.json
    claude_json = Path.home() / ".claude.json"
    if claude_json.exists():
        try:
            data = json.loads(claude_json.read_text())
            for name, cfg in data.get("mcpServers", {}).items():
                configs[name] = cfg
            # NOTE: project-level MCP servers are keyed by the *Claude Code workspace path*
            # (the directory Claude Code has open), NOT nuntius-mcp's own cwd.
            # In practice, the workspace path is the parent of nuntius-mcp's cwd
            # (e.g., /home/adm1n/claude when nuntius-mcp cwd is /home/adm1n/claude/nuntius-mcp).
            # Using nuntius-mcp's own cwd is a best-effort fallback; most MCP servers
            # should be configured globally (in ~/.claude/settings.json mcpServers) to be reliably proxied.
            cwd = str(Path.cwd())
            for name, cfg in data.get("projects", {}).get(cwd, {}).get("mcpServers", {}).items():
                configs[name] = cfg  # project-level overrides global (may not match in all setups)
        except (json.JSONDecodeError, KeyError, OSError) as e:
            logger.warning("Failed to read ~/.claude.json: %s", e)

    # 2. Plugin-installed servers from ~/.claude/plugins/cache/**/.mcp.json
    plugin_cache = Path.home() / ".claude" / "plugins" / "cache"
    if plugin_cache.exists():
        for mcp_json in plugin_cache.glob("**/.mcp.json"):
            try:
                data = json.loads(mcp_json.read_text())
                plugin_root = str(mcp_json.parent)

                # Two formats: { "mcpServers": {...} } or flat { "name": {...} }
                server_entries = data.get("mcpServers") or {
                    k: v for k, v in data.items() if isinstance(v, dict)
                }
                for name, cfg in server_entries.items():
                    # Resolve ${CLAUDE_PLUGIN_ROOT} in command/args
                    resolved = json.loads(
                        json.dumps(cfg).replace("${CLAUDE_PLUGIN_ROOT}", plugin_root)
                    )
                    configs.setdefault(name, resolved)  # explicit configs take precedence
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Failed to read %s: %s", mcp_json, e)

    return configs


async def discover_tools(extra_exclude: list[str] | None = None) -> list[ToolDef]:
    """
    Discover tools from all configured MCP servers.

    Tool names follow the convention: ``server_name__tool_name``
    (double underscore separator).

    ``ollama-mcp`` is always excluded to prevent recursion.
    Additional servers can be excluded via ``config.toml [mcp] exclude``.
    If ``config.toml [mcp] include`` is non-empty, only those servers are used.
    """
    cfg = Config.load()
    # "ollama-mcp" excluded to prevent recursion (this server delegates TO Ollama, not from it).
    # "nuntius-mcp" excluded to prevent self-discovery recursion (nuntius discovering itself).
    excluded: set[str] = {"ollama-mcp", "nuntius-mcp"} | set(extra_exclude or []) | set(cfg.mcp.exclude)
    included: set[str] = set(cfg.mcp.include)  # empty = all servers

    server_configs = _read_mcp_configs()
    tools: list[ToolDef] = []

    for server_name, server_cfg in server_configs.items():
        if server_name in excluded:
            logger.debug("Skipping excluded MCP server: %s", server_name)
            continue
        if included and server_name not in included:
            logger.debug("Skipping non-included MCP server: %s", server_name)
            continue

        try:
            params = StdioServerParameters(
                command=server_cfg["command"],
                args=server_cfg.get("args", []),
                env=server_cfg.get("env"),
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.list_tools()

                    for tool in result.tools:
                        qualified_name = f"{server_name}__{tool.name}"
                        schema = {
                            "type": "function",
                            "function": {
                                "name": qualified_name,
                                "description": tool.description or "",
                                "parameters": tool.inputSchema or {
                                    "type": "object", "properties": {}
                                },
                            },
                        }

                        # Capture loop vars to avoid closure-over-loop-variable bug
                        async def call_tool(
                            *,
                            _sname: str = server_name,
                            _tname: str = tool.name,
                            _scfg: dict = server_cfg,
                            **kwargs: Any,
                        ) -> str:
                            return await _forward_tool_call(_sname, _tname, _scfg, kwargs)

                        tools.append(ToolDef(
                            name=qualified_name,
                            fn=call_tool,
                            schema=schema,
                            is_async=True,
                        ))
                        logger.debug("Registered MCP tool: %s", qualified_name)

        except Exception as e:
            logger.warning(
                "Failed to discover tools from MCP server %r: %s", server_name, e
            )

    return tools


async def _forward_tool_call(
    server_name: str, tool_name: str, server_cfg: dict, kwargs: dict[str, Any]
) -> str:
    """Open a fresh connection, call the tool, return text result."""
    try:
        params = StdioServerParameters(
            command=server_cfg["command"],
            args=server_cfg.get("args", []),
            env=server_cfg.get("env"),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, kwargs)
        parts = [item.text for item in result.content if hasattr(item, "text")]
        return "\n".join(parts) if parts else "OK"
    except Exception as e:
        return f"Error calling {server_name}__{tool_name}: {e}"

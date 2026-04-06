from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class ToolDef:
    name: str
    fn: Callable
    schema: dict[str, Any]
    is_async: bool = False  # True for async fn (e.g. MCP proxy tools)


# Populated by tool modules on import
REGISTRY: dict[str, ToolDef] = {}


def register(name: str, schema: dict[str, Any]):
    """Decorator that registers a function as a named tool."""
    def decorator(fn: Callable) -> Callable:
        REGISTRY[name] = ToolDef(name=name, fn=fn, schema=schema)
        return fn
    return decorator


def get_enabled_tools(
    enable_all: bool,
    tools_list: list[str],
    config_allowed: list[str],
) -> list[ToolDef]:
    if enable_all:
        return list(REGISTRY.values())

    names = tools_list if tools_list else config_allowed
    result = []
    for name in names:
        if name in REGISTRY:
            result.append(REGISTRY[name])
        else:
            # Try as a server-name prefix: enable all tools from "server" → "server__*"
            prefix = name + "__"
            matched = [t for k, t in REGISTRY.items() if k.startswith(prefix)]
            if matched:
                result.extend(matched)
            else:
                logger.warning("Unknown tool name or server prefix %r — skipping", name)
    return result

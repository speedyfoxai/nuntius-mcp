# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Is

`nuntius-mcp` is a Python MCP server that lets Claude Code delegate agentic tasks to local/cloud Ollama models. Claude invokes the single `run_agent` MCP tool; nuntius-mcp runs an Ollama model in an agentic tool loop with access to **all MCP tools configured in Claude Code** (proxied natively via the MCP protocol), plus built-in fallback tools for file I/O and bash. Returns the final answer to Claude.

## Commands

```bash
# Install (development)
uv pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Run a single test
pytest tests/test_agent.py::test_agent_no_tools_returns_content -v

# Start MCP server (stdio — Claude Code invokes this automatically)
NUNTIUS_MODE=mcp python -m src

# Start web UI
NUNTIUS_MODE=ui python -m src

# Inspect MCP tools interactively
mcp dev src/server.py

# Docker: MCP only
docker compose up nuntius-mcp -d

# Docker: MCP + UI (optional profile)
docker compose --profile ui up -d
```

## Architecture

**Dual-mode app** — `NUNTIUS_MODE` env var determines behavior:
- `mcp` (default): FastMCP stdio server, invoked as subprocess by Claude Code
- `ui`: FastAPI HTTP server on port 7860 for config management

**Data flow:**
```
Claude Code → MCP tool call → src/server.py (run_agent)
    → src/agent.py (Ollama agentic loop)
        → src/tools/registry.py (merge MCP proxy tools + built-in fallbacks)
        → ollama.AsyncClient.chat(model, messages, tools=[...], stream=False)
        → tool_calls → route to MCPProxy or built-in → append results → loop
    → return final string to Claude
```

**MCP Proxy** (`src/tools/mcp_proxy.py`) — the core of the tool system. On startup it reads MCP server configs from:
1. `~/.claude.json` → `mcpServers` (global) and `projects[cwd].mcpServers` (project-level)
2. `~/.claude/plugins/cache/*/.mcp.json` (plugin-installed servers)

For each server it opens a `ClientSession` via `stdio_client(StdioServerParameters(...))`, calls `list_tools()`, and registers them as `server__tool_name` (e.g. `playwright__browser_screenshot`). Tool calls are forwarded to the appropriate server's `call_tool()`. Connections are lazy (on first use) and cached with an idle timeout.

`ollama-mcp` is auto-excluded to prevent recursion. Additional servers can be excluded via `config.toml`.

**Built-in tools** (`src/tools/file_ops.py`, `src/tools/bash.py`) — fallbacks active only when no MCP server covers the capability. File ops and bash have no standard MCP equivalent in the default setup. Web search and memory are covered by the `searxng` and `qdrant` MCP servers and are not duplicated as built-ins.

**Tool registry** — `src/tools/registry.py` holds `REGISTRY: dict[str, ToolDef]`. Built-in modules self-register via `@register(name, schema)` on import. MCP proxy tools are merged in at agent startup. All tools are off by default; `enable_all=True` or `tools=[...]` enables them per-call; `tools=` also accepts MCP server names to enable all tools from a server (e.g. `tools=["playwright"]`).

**Config** — `config/config.toml` is the single source of truth. `src/config.py` loads it into Pydantic models. `Config.resolve_model(alias)` translates short aliases (e.g. `"gpt"`) to raw Ollama model names. Unknown aliases pass through as-is.

**Run logging** — every completed agent run is appended as a JSON line to `logs/runs.jsonl`. Paths are anchored to `Path(__file__).parent.parent` (project root), not cwd.

## Infrastructure (LAN only)

| Service | Address |
|---------|---------|
| Ollama | `http://10.0.0.10:11434` |
| Qdrant | `http://10.0.0.22:6333` |
| SearXNG | `http://10.0.0.8:8888` |

## Known Gotchas

**MCP stdio transport** — `logging.basicConfig` must set `stream=sys.stderr`. Anything written to stdout corrupts the JSON-RPC stream. Never use `print()` in MCP mode.

**Tool arguments** — Ollama SDK may return `tool_call.function.arguments` as a JSON string. Always check `isinstance(args, str)` and `json.loads()` before `fn(**args)`.

**`ollama.chat()` streaming** — always pass `stream=False` explicitly. The default may produce an async iterator instead of a response object.

**Starlette form multi-values** — use `form.multi_items()` to collect multiple checkbox values with the same name. `form.getlist()` does not exist on Starlette `FormData`.

**MCP client lifecycle** — `stdio_client` is an async context manager that spawns a subprocess. Sessions must be initialized with `await session.initialize()` before calling `list_tools()` or `call_tool()`. Failing to do so raises a `RuntimeError`.

**Tool count bloat** ⚠️ — six MCP servers can surface 40-60 tools. Smaller Ollama models degrade with large tool lists. Use `tools=["server_name"]` to scope which servers Ollama sees per call. This is an open design risk to revisit.

## Key Design Decisions

- **MCP proxy is primary, built-ins are fallback.** External MCP tools take precedence; built-in file/bash tools only activate when no MCP server covers the capability.
- **Tool naming is always `server__tool`.** Adding a new MCP server must never rename existing tools. Flat names would create instability.
- **All servers exposed by default (opt-out).** `ollama-mcp` is auto-excluded to prevent recursion. Config: `[mcp] exclude = [...]` to add more; `[mcp] include = [...]` switches to opt-in.
- **`bash` and file tools are built-in fallbacks**, not MCP-proxied — there's no bash/filesystem MCP server in the default setup.
- **Model aliases live in `config/config.toml`**, not hardcoded. Unknown aliases fall through to raw Ollama model names.
- **UI is optional** — the MCP server has zero import dependency on `src/ui/`.
- **Qdrant collections are nuntius-owned** — independent from vera-ai. Default collection: `nuntius`. For Python code reference, query the `python_kb` collection.

## Testing Approach

- Built-in tool tests use `tmp_path` for file ops; `unittest.mock` for subprocess in bash tests.
- MCP proxy tests mock `ClientSession` and `stdio_client` entirely — no live MCP servers needed.
- Agent loop tests mock `ollama.AsyncClient` entirely — no live Ollama needed.
- Test `tool_call.function.arguments` as both a dict and a JSON string — the SDK may return either.
- Integration tests (live Ollama/Qdrant/SearXNG/MCP servers) are manual, run on deb9 (`10.0.0.48`).

## Docs

- Design spec: `docs/superpowers/specs/2026-04-02-nuntius-mcp-design.md`
- Implementation plan: `docs/superpowers/plans/2026-04-02-nuntius-mcp.md`
- Architecture decisions: `~/.claude/plans/woolly-wiggling-diffie.md`

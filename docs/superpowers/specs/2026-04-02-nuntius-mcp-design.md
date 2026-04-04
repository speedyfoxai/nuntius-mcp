# Nuntius-MCP Design Spec
**Date:** 2026-04-02

---

## Context

Claude Code has a rich tool ecosystem (file I/O, bash, web search, vector memory, etc.) but using them burns Claude's own context and costs. Nuntius-mcp delegates agentic tasks to local/cloud Ollama models that have the same tool access, returning a finished result. Claude offloads the heavy lifting; the local model does the work.

A lightweight optional web UI handles configuration, model aliases, tool defaults, and run history — without requiring it for the MCP server to function.

---

## Architecture: Dual-Mode Single App

One Python package, behavior determined by `NUNTIUS_MODE` env var:

- `NUNTIUS_MODE=mcp` (default) → stdio MCP server
- `NUNTIUS_MODE=ui` → FastAPI HTTP config/UI server

Both modes share all business logic, config loading, and tool implementations. Two entries in `docker-compose.yml` — one per mode.

---

## Project Structure

```
nuntius-mcp/
├── config/
│   └── config.toml            # Runtime config (volume-mounted, easy access)
├── logs/                      # Agent run logs (volume-mounted)
├── src/
│   ├── __init__.py
│   ├── __main__.py            # Entrypoint: routes to mcp or ui mode
│   ├── server.py              # FastMCP stdio MCP server
│   ├── agent.py               # Ollama agentic loop
│   ├── config.py              # Config loading, model alias resolution
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py        # Tool registry, enable/disable logic
│   │   ├── file_ops.py        # read_file, write_file, edit_file, glob_files, grep_content
│   │   ├── bash.py            # bash (sandboxed, off by default)
│   │   ├── web.py             # web_fetch, web_search (SearXNG)
│   │   └── memory.py          # qdrant_search, qdrant_store
│   └── ui/
│       ├── server.py          # FastAPI app
│       ├── routes.py          # API routes (config CRUD, run history)
│       ├── templates/         # Jinja2 HTML
│       │   ├── base.html
│       │   ├── dashboard.html
│       │   ├── models.html
│       │   ├── tools.html
│       │   └── settings.html
│       └── static/
│           ├── app.js         # Alpine.js components
│           └── style.css      # Tailwind (dark mode only)
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
└── .env.example
```

---

## Config Schema (`config/config.toml`)

```toml
[server]
log_level = "info"
max_iterations = 20

[ollama]
base_url = "http://10.0.0.10:11434"

[qdrant]
base_url = "http://10.0.0.22:6333"
embed_model = "nomic-embed-text"   # model used for embedding qdrant_store docs
default_collection = "nuntius"

[searxng]
base_url = "http://10.0.0.8:8888"

[ui]
port = 7860
host = "0.0.0.0"

[models]
default = "gpt"

[models.aliases]
gpt  = "gpt-oss:120b"
glm  = "glm-5:cloud"
kimi = "kimi-k2.5:cloud"
max  = "minimax-m2.7:cloud"

[tools.defaults]
# All tools off by default. List tool names to pre-enable globally.
# enable_all = true  # uncomment to enable everything by default
allowed = []
```

---

## MCP Interface

### Tool: `run_agent`

```python
@mcp.tool()
async def run_agent(
    prompt: str,
    model: str = "",           # empty = use config default; accepts alias or raw model name
    enable_all: bool = False,  # enable every tool
    tools: list[str] = [],     # granular: ["web_search", "read_file", ...]
    max_iterations: int = 0,   # 0 = use config default
    system_prompt: str = "",   # optional override
) -> str:
    """
    Run an Ollama model as an autonomous agent with access to tools.
    Returns the agent's final response as a string.
    """
```

### Available tool names (for `tools` parameter)

| Name | Description | Default |
|------|-------------|---------|
| `read_file` | Read file contents | off |
| `write_file` | Write/overwrite a file | off |
| `edit_file` | Targeted string replacement in file | off |
| `glob_files` | Find files by glob pattern | off |
| `grep_content` | Search file contents by regex | off |
| `bash` | Execute shell command | off |
| `web_fetch` | Fetch a URL and return content | off |
| `web_search` | SearXNG web search | off |
| `qdrant_search` | Semantic search in Qdrant collection | off |
| `qdrant_store` | Store document in Qdrant with embeddings | off |

---

## Agentic Loop (`src/agent.py`)

```
run_agent called
    → resolve model alias → raw Ollama model name
    → build enabled tool list (enable_all or tools param or config defaults)
    → convert tool list to Ollama tool JSON schemas
    → initialize messages = [system_prompt?, user: prompt]
    → loop (max_iterations):
        → ollama.chat(model, messages, tools=enabled_tools)
        → if response.message.tool_calls:
            → for each tool_call:
                → look up tool in registry
                → execute with provided arguments
                → append tool result to messages (role: "tool")
        → else:
            → return response.message.content  ← final answer
    → if max_iterations reached: return partial result with warning
```

Tool execution errors are caught per-tool, result is `"Error: <message>"` — loop continues.

Each completed run is appended to `logs/runs.jsonl` as a single JSON line: `{timestamp, model, prompt_snippet, status, iterations, duration_ms, result_snippet}`.

---

## Tool Registry (`src/tools/registry.py`)

Central registry maps tool names → callables and their Ollama-compatible JSON schemas. All tools are registered at import time. The registry:

- Provides `get_enabled_tools(enable_all, tools_list, config_defaults)` → `list[Tool]`
- Handles unknown tool names gracefully (logs warning, skips)
- Exposes Ollama-compatible schema for each tool

---

## Optional Web UI

Only runs when `NUNTIUS_MODE=ui`. The MCP server has zero dependency on it.

### Pages

| Page | Purpose |
|------|---------|
| **Dashboard** | Recent agent runs — model used, prompt snippet, status, duration, iteration count (sourced from `logs/runs.jsonl`) |
| **Models** | View/add/edit/delete model aliases; set default model |
| **Tools** | Toggle per-tool global defaults; test individual tools |
| **Settings** | Ollama/Qdrant/SearXNG endpoints; max_iterations; log level |

### Stack
- **FastAPI** + **Jinja2** templates
- **HTMX** for partial page updates (no full-page reloads)
- **Alpine.js** for reactive UI state
- **Tailwind CSS** — dark mode only, no light mode toggle

Config changes through the UI write directly to `config/config.toml`.

---

## Claude Code Integration

Register as MCP server in `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "nuntius": {
      "command": "python",
      "args": ["-m", "src"],
      "cwd": "/home/adm1n/claude/nuntius-mcp",
      "env": {
        "NUNTIUS_MODE": "mcp"
      }
    }
  }
}
```

Or via `uv run`:
```json
{
  "command": "uv",
  "args": ["run", "python", "-m", "src"],
  "cwd": "/home/adm1n/claude/nuntius-mcp"
}
```

---

## Docker Deployment

```yaml
services:
  nuntius-mcp:
    build: .
    container_name: nuntius-mcp
    env_file: .env
    environment:
      - NUNTIUS_MODE=mcp
    volumes:
      - ./config:/app/config:ro
      - ./logs:/app/logs:rw
    network_mode: "host"
    restart: unless-stopped

  nuntius-ui:
    build: .
    container_name: nuntius-ui
    env_file: .env
    environment:
      - NUNTIUS_MODE=ui
    volumes:
      - ./config:/app/config:rw    # UI needs write access to save settings
      - ./logs:/app/logs:rw
    network_mode: "host"
    restart: unless-stopped
    profiles: ["ui"]               # optional: docker compose --profile ui up
```

UI container is in the `ui` profile — not started unless explicitly requested.

---

## Key Dependencies

```toml
[project]
dependencies = [
    "mcp[cli]",          # FastMCP stdio server
    "ollama",            # Ollama Python client
    "qdrant-client",     # Qdrant vector DB
    "httpx",             # async HTTP (SearXNG, web_fetch)
    "fastapi",           # UI HTTP server
    "uvicorn",           # ASGI server
    "jinja2",            # HTML templates
    "pydantic",          # config validation
    "tomli; python_version < '3.11'",  # TOML parsing
]
```

---

## Testing Approach

1. **Unit tests** — each tool in isolation with mocked external calls (pytest + respx for httpx mocking)
2. **Agent loop tests** — mock Ollama responses to test tool dispatch, iteration limits, error handling
3. **Integration tests** — live calls to Ollama/Qdrant/SearXNG on LAN (run manually on deb9)
4. **MCP protocol test** — use `mcp dev src/server.py` to inspect tools exposed to clients
5. **UI smoke test** — start UI server, verify pages load, config saves correctly

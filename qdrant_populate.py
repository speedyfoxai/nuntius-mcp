#!/usr/bin/env python3
"""
One-time script to populate nuntius_kb with all project documentation.
Run: python3 qdrant_populate.py
"""

import json
import sys
import urllib.request
import uuid
from datetime import date

OLLAMA_URL = "http://10.0.0.10:11434"
QDRANT_URL = "http://10.0.0.22:6333"
EMBED_MODEL = "snowflake-arctic-embed2:latest"
COLLECTION = "nuntius_kb"
TODAY = str(date.today())


def _post(url, body, method="POST"):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read())


def embed(text):
    result = _post(f"{OLLAMA_URL}/api/embed", {"model": EMBED_MODEL, "input": text})
    return result["embeddings"][0]


def create_collection():
    try:
        _get(f"{QDRANT_URL}/collections/{COLLECTION}")
        print(f"Collection '{COLLECTION}' already exists, skipping creation.")
        return
    except Exception:
        pass
    _post(f"{QDRANT_URL}/collections/{COLLECTION}",
          {"vectors": {"size": 1024, "distance": "Cosine"}}, method="PUT")
    print(f"Created collection '{COLLECTION}'")


def add(topic, entry_type, title, content):
    vector = embed(f"{title}\n{content}")
    payload = {"type": entry_type, "topic": topic, "title": title,
               "content": content, "date": TODAY, "status": "current"}
    point_id = str(uuid.uuid4())
    _post(f"{QDRANT_URL}/collections/{COLLECTION}/points",
          {"points": [{"id": point_id, "vector": vector, "payload": payload}]},
          method="PUT")
    print(f"  + [{topic}] {title}")
    return point_id


# ── Document entries ───────────────────────────────────────────────────────────

ENTRIES = [

    # ── Architecture ──────────────────────────────────────────────────────────

    ("architecture", "reference", "What nuntius-mcp is",
     """nuntius-mcp is a Python MCP server that lets Claude Code delegate agentic tasks to local/cloud Ollama models.
Claude invokes the single `run_agent` MCP tool; nuntius-mcp runs an Ollama model in an agentic tool loop
with access to all MCP tools configured in Claude Code (proxied natively via the MCP protocol),
plus built-in fallback tools for file I/O and bash. Returns the final answer to Claude.
Purpose: offload heavy tool-using agentic work from Claude's context/cost to local Ollama models."""),

    ("architecture", "reference", "Dual-mode design",
     """One Python package, behavior determined by NUNTIUS_MODE env var:
- NUNTIUS_MODE=mcp (default): FastMCP stdio server, invoked as subprocess by Claude Code
- NUNTIUS_MODE=ui: FastAPI HTTP server on port 7860 for config management
Both modes share all business logic, config loading, and tool implementations.
Two entries in docker-compose.yml — one per mode. UI is optional; MCP server has zero import dependency on src/ui/."""),

    ("architecture", "reference", "Data flow",
     """Claude Code → MCP tool call → src/server.py (run_agent)
    → src/agent.py (Ollama agentic loop)
        → src/tools/registry.py (merge MCP proxy tools + built-in fallbacks)
        → ollama.AsyncClient.chat(model, messages, tools=[...], stream=False)
        → tool_calls → route to MCPProxy or built-in → append results → loop
    → return final string to Claude"""),

    ("architecture", "reference", "Project file map",
     """Key files and responsibilities:
src/__main__.py       — entrypoint, routes to MCP or UI mode via NUNTIUS_MODE
src/server.py         — FastMCP stdio MCP server, run_agent tool definition
src/agent.py          — Ollama agentic loop, run logging to logs/runs.jsonl
src/config.py         — Pydantic config models, TOML loading, model alias resolution
src/tools/registry.py — ToolDef dataclass, REGISTRY dict, get_enabled_tools()
src/tools/file_ops.py — read_file, write_file, edit_file, glob_files, grep_content
src/tools/bash.py     — bash subprocess with timeout
src/tools/mcp_proxy.py — reads Claude Code MCP configs, opens ClientSessions, proxies tool calls
config/config.toml    — runtime config (volume-mounted)
logs/runs.jsonl       — append-only agent run log (JSON lines)
docker-compose.yml    — nuntius-mcp service + nuntius-ui service (ui profile)"""),

    # ── MCP Proxy ─────────────────────────────────────────────────────────────

    ("mcp-proxy", "reference", "MCP Proxy overview",
     """src/tools/mcp_proxy.py is the core of the tool system. On startup it reads MCP server configs from:
1. ~/.claude.json → mcpServers (global) and projects[cwd].mcpServers (project-level)
2. ~/.claude/plugins/cache/*/.mcp.json (plugin-installed servers)

For each server it opens a ClientSession via stdio_client(StdioServerParameters(...)),
calls list_tools(), and registers them as server__tool_name (e.g. playwright__browser_screenshot).
Tool calls are forwarded to the appropriate server's call_tool().
Connections are lazy (on first use) and cached with an idle timeout."""),

    ("mcp-proxy", "decision", "Tool naming: always server__tool",
     """All MCP proxy tools are named server__tool_name (double underscore separator).
Example: playwright__browser_screenshot, searxng__search, qdrant__store.
This is a hard design decision: adding a new MCP server must never rename existing tools.
Flat names would create instability across Ollama model calls that reference tool names."""),

    ("mcp-proxy", "decision", "ollama-mcp auto-excluded to prevent recursion",
     """The ollama-mcp server (nuntius itself) is automatically excluded from the MCP proxy tool list.
This prevents infinite recursion where the Ollama agent calls run_agent on itself.
Additional servers can be excluded via config.toml [mcp] exclude = [...].
Config also supports [mcp] include = [...] to switch to opt-in mode."""),

    ("mcp-proxy", "reference", "MCP client lifecycle gotcha",
     """stdio_client is an async context manager that spawns a subprocess.
Sessions must be initialized with: await session.initialize()
BEFORE calling list_tools() or call_tool().
Failing to do so raises a RuntimeError.
MCP stdio transport: logging.basicConfig must set stream=sys.stderr.
Anything written to stdout corrupts the JSON-RPC stream. Never use print() in MCP mode."""),

    # ── Tools ─────────────────────────────────────────────────────────────────

    ("tools", "reference", "Tool registry",
     """src/tools/registry.py holds REGISTRY: dict[str, ToolDef].
Built-in modules self-register via @register(name, schema) on import.
MCP proxy tools are merged in at agent startup.
All tools are off by default.
enable_all=True or tools=[...] enables them per-call.
tools= also accepts MCP server names to enable all tools from a server (e.g. tools=["playwright"]).
get_enabled_tools(enable_all, tools_list, config_defaults) → list[Tool]"""),

    ("tools", "reference", "Built-in tools (fallbacks)",
     """Built-in tools are active only when no MCP server covers the capability.
File ops and bash have no standard MCP equivalent in the default setup.
Web search and memory are covered by searxng and qdrant MCP servers (not duplicated as built-ins).

Built-in tools:
- read_file      — read file contents (off by default)
- write_file     — write/overwrite a file (off by default)
- edit_file      — targeted string replacement (off by default)
- glob_files     — find files by glob pattern (off by default)
- grep_content   — search file contents by regex (off by default)
- bash           — execute shell command, sandboxed, off by default"""),

    ("tools", "reference", "Available MCP tool names for run_agent tools parameter",
     """When calling run_agent, the tools parameter accepts:
- Individual tool names: ["web_search", "read_file", "qdrant_search"]
- MCP server names to enable all tools from that server: ["playwright", "searxng"]
- enable_all=True to enable everything

MCP proxy tool names use server__tool format, e.g.:
- playwright__browser_screenshot
- searxng__searxng_search
- qdrant__qdrant_search

Tool count warning: 6 MCP servers can surface 40-60 tools.
Smaller Ollama models degrade with large tool lists — use tools=["server_name"] to scope."""),

    ("tools", "decision", "MCP proxy is primary, built-ins are fallback",
     """External MCP tools take precedence over built-ins.
Built-in file/bash tools only activate when no MCP server covers the capability.
This keeps the system extensible — add an MCP server, no code changes needed.
The design avoids tool duplication and keeps the registry clean."""),

    # ── Agent ─────────────────────────────────────────────────────────────────

    ("agent", "reference", "Agentic loop",
     """run_agent called:
1. Resolve model alias → raw Ollama model name
2. Build enabled tool list (enable_all or tools param or config defaults)
3. Convert tool list to Ollama tool JSON schemas
4. Initialize messages = [system_prompt?, user: prompt]
5. Loop (max_iterations):
   a. ollama.AsyncClient.chat(model, messages, tools=enabled_tools, stream=False)
   b. If response.message.tool_calls:
      - For each tool_call: look up in registry → execute → append result (role: "tool")
   c. Else: return response.message.content ← final answer
6. If max_iterations reached: return partial result with warning

Tool execution errors caught per-tool, result is "Error: <message>" — loop continues."""),

    ("agent", "reference", "Run logging",
     """Every completed agent run is appended as a JSON line to logs/runs.jsonl.
Format: {timestamp, model, prompt_snippet, status, iterations, duration_ms, result_snippet}
Paths are anchored to Path(__file__).parent.parent (project root), not cwd.
The UI Dashboard reads this file to show recent runs."""),

    ("agent", "reference", "Ollama SDK gotchas",
     """1. tool_call.function.arguments may be a JSON string, not a dict.
   Always check isinstance(args, str) and json.loads() before fn(**args).
2. ollama.chat() streaming: always pass stream=False explicitly.
   The default may produce an async iterator instead of a response object.
3. Model alias resolution: Config.resolve_model(alias) translates short aliases
   (e.g. "gpt") to raw Ollama model names. Unknown aliases pass through as-is."""),

    # ── Config ────────────────────────────────────────────────────────────────

    ("config", "reference", "config.toml schema",
     """config/config.toml is the single source of truth. Full schema:

[server]
log_level = "info"
max_iterations = 20

[ollama]
base_url = "http://10.0.0.10:11434"

[qdrant]
base_url = "http://10.0.0.22:6333"
embed_model = "nomic-embed-text"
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

[mcp]
exclude = []   # MCP server names to exclude from proxy (ollama-mcp always excluded)
# include = []  # switch to opt-in mode

[tools]
enable_all = false
allowed = []"""),

    ("config", "reference", "Model aliases",
     """Model aliases are defined in config/config.toml [models.aliases].
Config.resolve_model(alias) translates short names to raw Ollama model names.
Unknown aliases pass through as-is (raw model names work directly).

Current aliases:
gpt  = gpt-oss:120b       (large open-weights GPT-class model)
glm  = glm-5:cloud        (Zhipu GLM cloud model)
kimi = kimi-k2.5:cloud    (Moonshot Kimi cloud model)
max  = minimax-m2.7:cloud (MiniMax cloud model)
qwen = qwen3-coder:480b-cloud (Qwen coder, very large)"""),

    # ── run_agent MCP tool ────────────────────────────────────────────────────

    ("architecture", "reference", "run_agent MCP tool signature",
     """The single MCP tool exposed to Claude Code:

@mcp.tool()
async def run_agent(
    prompt: str,
    model: str = "",           # empty = use config default; accepts alias or raw name
    enable_all: bool = False,  # enable every registered tool
    tools: list[str] = [],     # specific tools or MCP server names
    max_iterations: int = 0,   # 0 = use config default (20)
    system_prompt: str = "",   # optional system prompt override
) -> str:
    # Returns agent's final response as a string

Example call from Claude:
  run_agent(prompt="Search for Python async patterns", tools=["searxng"])
  run_agent(prompt="Fix the bug in agent.py", enable_all=True, model="kimi")"""),

    # ── Infrastructure ────────────────────────────────────────────────────────

    ("infrastructure", "reference", "LAN services",
     """All services are LAN-only (not public internet):
Ollama:   http://10.0.0.10:11434  — local/cloud Ollama models
Qdrant:   http://10.0.0.22:6333  — vector database
SearXNG:  http://10.0.0.8:8888   — self-hosted web search

Development machine: deb9 (10.0.0.48), user n8n, /home/n8n/vera-ai/
Docker host: deb8 (10.0.0.46)
Project path: /home/adm1n/claude/nuntius-mcp/"""),

    ("infrastructure", "reference", "Claude Code integration",
     """Register nuntius-mcp as MCP server in ~/.claude/settings.json:
{
  "mcpServers": {
    "nuntius": {
      "command": "uv",
      "args": ["run", "python", "-m", "src"],
      "cwd": "/home/adm1n/claude/nuntius-mcp"
    }
  }
}
Or with explicit env:
{
  "command": "python",
  "args": ["-m", "src"],
  "cwd": "/home/adm1n/claude/nuntius-mcp",
  "env": {"NUNTIUS_MODE": "mcp"}
}"""),

    ("infrastructure", "reference", "Docker deployment",
     """docker-compose.yml has two services:
1. nuntius-mcp: NUNTIUS_MODE=mcp, config volume read-only, logs volume rw
2. nuntius-ui:  NUNTIUS_MODE=ui, config volume rw (UI writes config), profiles: ["ui"]

UI service only starts with: docker compose --profile ui up
MCP service: docker compose up nuntius-mcp -d

Both use network_mode: "host" to access LAN services directly."""),

    ("infrastructure", "reference", "Qdrant collections owned by nuntius",
     """nuntius_kb — this collection, project documentation and decisions
nuntius    — default collection for agent qdrant_store tool calls (runtime data)
python_kb  — Python code reference, query with: qdrant_search(query, collection="python_kb")

nuntius collections are independent from vera-ai collections."""),

    # ── UI ────────────────────────────────────────────────────────────────────

    ("ui", "reference", "Web UI pages and stack",
     """Optional web UI, only runs when NUNTIUS_MODE=ui on port 7860.
MCP server has zero import dependency on src/ui/.

Pages:
- Dashboard  — recent agent runs (model, prompt snippet, status, duration, iterations)
             sourced from logs/runs.jsonl
- Models     — view/add/edit/delete model aliases; set default model
- Tools      — toggle per-tool global defaults; test individual tools
- Settings   — Ollama/Qdrant/SearXNG endpoints; max_iterations; log level

Stack: FastAPI + Jinja2 + HTMX (partial updates) + Alpine.js (reactive state) + Tailwind CSS (dark mode only)
Config changes through UI write directly to config/config.toml."""),

    # ── Testing ───────────────────────────────────────────────────────────────

    ("testing", "reference", "Testing approach and patterns",
     """Test locations: tests/test_config.py, tests/tools/, tests/test_agent.py, tests/test_registry.py

Patterns:
- Built-in tool tests: tmp_path for file ops; unittest.mock for subprocess in bash tests
- MCP proxy tests: mock ClientSession and stdio_client entirely — no live MCP servers
- Agent loop tests: mock ollama.AsyncClient entirely — no live Ollama needed
- Always test tool_call.function.arguments as BOTH dict and JSON string (SDK may return either)
- Integration tests (live Ollama/Qdrant/SearXNG/MCP): manual, run on deb9 (10.0.0.48)

Commands:
  pytest tests/ -v
  pytest tests/test_agent.py::test_agent_no_tools_returns_content -v
  mcp dev src/server.py   # inspect MCP tools interactively"""),

    # ── Gotchas ───────────────────────────────────────────────────────────────

    ("gotchas", "finding", "Known gotchas and pitfalls",
     """1. MCP stdio transport: logging.basicConfig must set stream=sys.stderr.
   Anything written to stdout corrupts the JSON-RPC stream. Never use print() in MCP mode.

2. Tool arguments: Ollama SDK may return tool_call.function.arguments as a JSON string.
   Always check isinstance(args, str) and json.loads() before fn(**args).

3. ollama.chat() streaming: always pass stream=False explicitly.
   Default may produce async iterator instead of response object.

4. Starlette form multi-values: use form.multi_items() to collect multiple checkbox values
   with same name. form.getlist() does not exist on Starlette FormData.

5. MCP client lifecycle: await session.initialize() REQUIRED before list_tools() or call_tool().
   Failing to do so raises RuntimeError.

6. Tool count bloat: 6 MCP servers can surface 40-60 tools.
   Smaller Ollama models degrade with large tool lists.
   Use tools=["server_name"] to scope which servers Ollama sees per call."""),

    # ── Key decisions ─────────────────────────────────────────────────────────

    ("decisions", "decision", "Key design decisions",
     """1. MCP proxy is primary, built-ins are fallback.
   External MCP tools take precedence; built-in file/bash only activate when no MCP server covers it.

2. Tool naming is always server__tool (double underscore).
   Adding a new MCP server must never rename existing tools. Flat names create instability.

3. All MCP servers exposed by default (opt-out model).
   ollama-mcp is auto-excluded to prevent recursion.
   Config: [mcp] exclude=[...] to add more; [mcp] include=[...] switches to opt-in.

4. bash and file tools are built-in fallbacks, not MCP-proxied.
   No bash/filesystem MCP server in default setup.

5. Model aliases live in config/config.toml, not hardcoded.
   Unknown aliases fall through to raw Ollama model names.

6. UI is optional — MCP server has zero import dependency on src/ui/.

7. Qdrant collections are nuntius-owned, independent from vera-ai.
   Default collection: nuntius. For Python code reference: python_kb."""),

    # ── Tech stack ────────────────────────────────────────────────────────────

    ("architecture", "reference", "Tech stack and key dependencies",
     """Python 3.11+, key packages:
- mcp[cli]>=1.2.0       — FastMCP stdio server
- ollama>=0.4.0         — Ollama Python client (async)
- qdrant-client>=1.9.0  — Qdrant vector DB client
- httpx>=0.27.0         — async HTTP (SearXNG, web_fetch)
- fastapi>=0.111.0      — UI HTTP server
- uvicorn>=0.30.0       — ASGI server
- jinja2>=3.1.0         — HTML templates
- pydantic>=2.0.0       — config validation
- tomli-w>=1.0.0        — TOML writing

Dev: pytest>=8.0.0, pytest-asyncio>=0.23.0, respx>=0.21.0

Install: uv pip install -e ".[dev]"
Start MCP: NUNTIUS_MODE=mcp python -m src
Start UI:  NUNTIUS_MODE=ui python -m src"""),

]


def main():
    print(f"Creating collection '{COLLECTION}'...")
    create_collection()

    print(f"\nPopulating {len(ENTRIES)} entries...\n")
    for topic, entry_type, title, content in ENTRIES:
        add(topic, entry_type, title, content)

    print(f"\nDone. Added {len(ENTRIES)} entries to '{COLLECTION}'.")


if __name__ == "__main__":
    main()

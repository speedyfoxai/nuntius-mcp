# Nuntius-MCP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an MCP server that lets Claude Code delegate agentic tasks to local Ollama models, giving them access to all Claude Code tools via a configurable tool loop.

**Architecture:** Dual-mode Python package — `NUNTIUS_MODE=mcp` runs a FastMCP stdio server exposing one `run_agent` tool; `NUNTIUS_MODE=ui` runs a FastAPI web UI for configuration. Both modes share config loading and tool implementations. The Ollama agentic loop calls tools, feeds results back, and returns the final answer to Claude.

**Tech Stack:** Python 3.11+, FastMCP (mcp[cli]), ollama, qdrant-client, httpx, FastAPI, uvicorn, Jinja2, pytest, respx

> **Reference:** For Python code examples and patterns during implementation, query the `python_kb` Qdrant collection via `qdrant_search(query, collection="python_kb")`.

---

## File Map

| File | Responsibility |
|------|---------------|
| `pyproject.toml` | Project metadata, dependencies, scripts |
| `config/config.toml` | Runtime config (TOML, volume-mounted) |
| `.env.example` | Docker env template |
| `src/__init__.py` | Empty package marker |
| `src/__main__.py` | Entrypoint — routes to MCP or UI mode via `NUNTIUS_MODE` |
| `src/config.py` | Pydantic config models, TOML loading, model alias resolution |
| `src/server.py` | FastMCP stdio server, `run_agent` MCP tool definition |
| `src/agent.py` | Ollama agentic loop, run logging to `logs/runs.jsonl` |
| `src/tools/__init__.py` | Re-exports `REGISTRY` |
| `src/tools/registry.py` | `ToolDef` dataclass, `REGISTRY` dict, `get_enabled_tools()` |
| `src/tools/file_ops.py` | `read_file`, `write_file`, `edit_file`, `glob_files`, `grep_content` |
| `src/tools/bash.py` | `bash` — subprocess with timeout |
| `src/tools/web.py` | `web_fetch`, `web_search` (SearXNG via httpx) |
| `src/tools/memory.py` | `qdrant_search`, `qdrant_store` (embedding via Ollama) |
| `src/ui/__init__.py` | Empty package marker |
| `src/ui/server.py` | FastAPI app factory, static + template mount |
| `src/ui/routes.py` | API routes: dashboard, models CRUD, tools toggle, settings save |
| `src/ui/templates/base.html` | Shared dark-mode layout (Tailwind CDN, Alpine, HTMX) |
| `src/ui/templates/dashboard.html` | Recent runs from `logs/runs.jsonl` |
| `src/ui/templates/models.html` | Alias CRUD |
| `src/ui/templates/tools.html` | Per-tool enable/disable |
| `src/ui/templates/settings.html` | Endpoint + server settings |
| `src/ui/static/app.js` | Alpine.js component definitions |
| `Dockerfile` | Multi-stage Python image |
| `docker-compose.yml` | MCP service + UI service (ui profile) |
| `tests/test_config.py` | Config loading and model resolution |
| `tests/tools/test_file_ops.py` | File tool unit tests (tmp_path) |
| `tests/tools/test_bash.py` | Bash tool tests (echo, timeout) |
| `tests/tools/test_web.py` | Web tool tests (respx mocks) |
| `tests/tools/test_memory.py` | Memory tool tests (mocked qdrant + httpx) |
| `tests/test_agent.py` | Agent loop unit tests (mocked ollama) |
| `tests/test_registry.py` | Tool registry enable/disable logic |

---

## Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `config/config.toml`
- Create: `.env.example`
- Create: `src/__init__.py`
- Create: `logs/.gitkeep`

- [ ] **Step 1: Create pyproject.toml**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "nuntius-mcp"
version = "0.1.0"
description = "MCP server that delegates agentic tasks to Ollama models"
requires-python = ">=3.11"
dependencies = [
    "mcp[cli]>=1.2.0",
    "ollama>=0.4.0",
    "qdrant-client>=2.0.0",
    "httpx>=0.27.0",
    "fastapi>=0.111.0",
    "uvicorn>=0.30.0",
    "jinja2>=3.1.0",
    "pydantic>=2.0.0",
    "tomli-w>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "respx>=0.21.0",
]

[project.scripts]
nuntius = "src.__main__:main"

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 2: Create config/config.toml**

```toml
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
host = "127.0.0.1"  # localhost only — change to "0.0.0.0" to expose on LAN (no auth implemented)

[models]
default = "gpt"

[models.aliases]
gpt  = "gpt-oss:120b"
glm  = "glm-5:cloud"
kimi = "kimi-k2.5:cloud"
max  = "minimax-m2.7:cloud"

[tools]
enable_all = false
allowed = []
```

- [ ] **Step 3: Create .gitignore**

```gitignore
__pycache__/
*.py[cod]
.venv/
venv/
.env
logs/*.jsonl
!logs/.gitkeep
.pytest_cache/
*.egg-info/
dist/
build/
```

- [ ] **Step 4: Create .env.example**

```bash
APP_UID=1000
APP_GID=1000
TZ=America/Chicago
NUNTIUS_MODE=mcp
```

- [ ] **Step 5: Create empty package files and log placeholder**

```bash
touch src/__init__.py logs/.gitkeep
mkdir -p tests/tools src/ui/templates src/ui/static
touch tests/__init__.py tests/tools/__init__.py src/ui/__init__.py
```

- [ ] **Step 6: Install dependencies**

```bash
cd /home/adm1n/claude/nuntius-mcp
uv pip install -e ".[dev]"
```

Expected: packages installed without errors.

- [ ] **Step 7: Commit**

```bash
git init
git add pyproject.toml config/config.toml .gitignore .env.example src/__init__.py src/ui/__init__.py logs/.gitkeep tests/__init__.py tests/tools/__init__.py
git commit -m "feat: project scaffolding and config"
```

---

## Task 2: Config System

**Files:**
- Create: `src/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_config.py
import pytest
from pathlib import Path
from src.config import Config

def test_defaults_when_no_file(tmp_path):
    cfg = Config.load(tmp_path / "nonexistent.toml")
    assert cfg.server.max_iterations == 20
    assert cfg.models.default == "gpt"
    assert cfg.tools.enable_all is False

def test_loads_toml(tmp_path):
    toml = tmp_path / "config.toml"
    toml.write_text("""
[server]
max_iterations = 5
[models]
default = "kimi"
[models.aliases]
kimi = "kimi-k2.5:cloud"
[tools]
enable_all = true
allowed = ["bash"]
""")
    cfg = Config.load(toml)
    assert cfg.server.max_iterations == 5
    assert cfg.models.default == "kimi"
    assert cfg.tools.enable_all is True

def test_resolve_model_alias():
    cfg = Config.load(Path("config/config.toml"))
    assert cfg.resolve_model("gpt") == "gpt-oss:120b"

def test_resolve_model_raw_passthrough():
    cfg = Config.load(Path("config/config.toml"))
    assert cfg.resolve_model("qwen2.5:72b") == "qwen2.5:72b"

def test_resolve_model_empty_uses_default():
    cfg = Config.load(Path("config/config.toml"))
    resolved = cfg.resolve_model("")
    assert resolved == cfg.resolve_model(cfg.models.default)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_config.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.config'`

- [ ] **Step 3: Implement src/config.py**

```python
from __future__ import annotations
import time
import tomllib
from pathlib import Path
from pydantic import BaseModel

_cache: tuple[float, "Config"] | None = None  # (mtime, config)
_CACHE_TTL = 5.0  # seconds — re-read config if file changed


class ServerConfig(BaseModel):
    log_level: str = "info"
    max_iterations: int = 20


class OllamaConfig(BaseModel):
    base_url: str = "http://10.0.0.10:11434"


class QdrantConfig(BaseModel):
    base_url: str = "http://10.0.0.22:6333"
    embed_model: str = "nomic-embed-text"
    default_collection: str = "nuntius"


class SearXNGConfig(BaseModel):
    base_url: str = "http://10.0.0.8:8888"


class UIConfig(BaseModel):
    port: int = 7860
    host: str = "127.0.0.1"  # localhost only by default — set "0.0.0.0" to expose on LAN (no auth)


class ModelsConfig(BaseModel):
    default: str = "gpt"
    aliases: dict[str, str] = {}


class ToolsConfig(BaseModel):
    enable_all: bool = False
    allowed: list[str] = []


class Config(BaseModel):
    server: ServerConfig = ServerConfig()
    ollama: OllamaConfig = OllamaConfig()
    qdrant: QdrantConfig = QdrantConfig()
    searxng: SearXNGConfig = SearXNGConfig()
    ui: UIConfig = UIConfig()
    models: ModelsConfig = ModelsConfig()
    tools: ToolsConfig = ToolsConfig()

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        global _cache
        if path is None:
            path = Path(__file__).parent.parent / "config" / "config.toml"
        if not path.exists():
            return cls()
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return cls()
        if _cache is not None and _cache[0] == mtime:
            return _cache[1]
        with open(path, "rb") as f:
            data = tomllib.load(f)
        cfg = cls.model_validate(data)
        _cache = (mtime, cfg)
        return cfg

    def resolve_model(self, model: str) -> str:
        if not model:
            model = self.models.default
        return self.models.aliases.get(model, model)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_config.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/config.py tests/test_config.py
git commit -m "feat: config loading with Pydantic and model alias resolution"
```

---

## Task 3: Tool Registry

**Files:**
- Create: `src/tools/__init__.py`
- Create: `src/tools/registry.py`
- Create: `tests/test_registry.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_registry.py
import pytest
from src.tools.registry import ToolDef, REGISTRY, get_enabled_tools


def test_registry_is_dict():
    assert isinstance(REGISTRY, dict)


def test_all_tool_names_present():
    expected = {
        "read_file", "write_file", "edit_file", "glob_files", "grep_content",
        "bash", "web_fetch", "web_search", "qdrant_search", "qdrant_store",
    }
    assert expected == set(REGISTRY.keys())


def test_tooldef_has_required_fields():
    for name, tool in REGISTRY.items():
        assert isinstance(tool, ToolDef), f"{name} is not a ToolDef"
        assert callable(tool.fn), f"{name}.fn not callable"
        assert isinstance(tool.schema, dict), f"{name}.schema not dict"
        assert tool.schema.get("type") == "function"


def test_get_enabled_tools_all_off_by_default():
    tools = get_enabled_tools(enable_all=False, tools_list=[], config_allowed=[])
    assert tools == []


def test_get_enabled_tools_enable_all():
    tools = get_enabled_tools(enable_all=True, tools_list=[], config_allowed=[])
    assert len(tools) == 10


def test_get_enabled_tools_granular():
    tools = get_enabled_tools(enable_all=False, tools_list=["web_search", "read_file"], config_allowed=[])
    names = [t.name for t in tools]
    assert "web_search" in names
    assert "read_file" in names
    assert "bash" not in names


def test_get_enabled_tools_config_defaults():
    tools = get_enabled_tools(enable_all=False, tools_list=[], config_allowed=["web_search"])
    names = [t.name for t in tools]
    assert names == ["web_search"]


def test_get_enabled_tools_unknown_name_skipped():
    tools = get_enabled_tools(enable_all=False, tools_list=["nonexistent"], config_allowed=[])
    assert tools == []
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_registry.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.tools.registry'`

- [ ] **Step 3: Implement src/tools/registry.py**

```python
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
            logger.warning("Unknown tool name %r — skipping", name)
    return result
```

- [ ] **Step 4: Create src/tools/__init__.py with temporary guard**

```python
# src/tools/__init__.py
import logging
from src.tools.registry import REGISTRY, get_enabled_tools

logger = logging.getLogger(__name__)

for _mod in ["file_ops", "bash", "web", "memory"]:
    try:
        __import__(f"src.tools.{_mod}")
    except ImportError as e:
        logger.warning("Tool module %s failed to import: %s", _mod, e)

__all__ = ["REGISTRY", "get_enabled_tools"]
```

- [ ] **Step 5: Run passing subset of registry tests**

```bash
pytest tests/test_registry.py::test_registry_is_dict tests/test_registry.py::test_get_enabled_tools_all_off_by_default -v
```

Expected: 2 passed (remaining tests need tool modules — complete in Tasks 4-7)

- [ ] **Step 6: Commit**

```bash
git add src/tools/__init__.py src/tools/registry.py tests/test_registry.py
git commit -m "feat: tool registry with enable/disable logic"
```

---

## Task 4: File Operation Tools

**Files:**
- Create: `src/tools/file_ops.py`
- Create: `tests/tools/test_file_ops.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/tools/test_file_ops.py
import pytest
from pathlib import Path


@pytest.fixture(autouse=True)
def _import_tools():
    import src.tools.file_ops  # noqa — trigger registration


def test_read_file(tmp_path):
    from src.tools.registry import REGISTRY
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    result = REGISTRY["read_file"].fn(str(f))
    assert result == "hello world"


def test_read_file_missing(tmp_path):
    from src.tools.registry import REGISTRY
    result = REGISTRY["read_file"].fn(str(tmp_path / "nope.txt"))
    assert result.startswith("Error:")


def test_write_file(tmp_path):
    from src.tools.registry import REGISTRY
    path = str(tmp_path / "out.txt")
    result = REGISTRY["write_file"].fn(path, "content")
    assert result == "OK"
    assert Path(path).read_text() == "content"


def test_edit_file(tmp_path):
    from src.tools.registry import REGISTRY
    f = tmp_path / "edit.txt"
    f.write_text("foo bar foo")
    result = REGISTRY["edit_file"].fn(str(f), "foo", "baz", False)
    assert result == "OK"
    assert f.read_text() == "baz bar foo"


def test_edit_file_replace_all(tmp_path):
    from src.tools.registry import REGISTRY
    f = tmp_path / "edit.txt"
    f.write_text("foo bar foo")
    result = REGISTRY["edit_file"].fn(str(f), "foo", "baz", True)
    assert result == "OK"
    assert f.read_text() == "baz bar baz"


def test_edit_file_not_found(tmp_path):
    from src.tools.registry import REGISTRY
    result = REGISTRY["edit_file"].fn(str(tmp_path / "nope.txt"), "a", "b", False)
    assert result.startswith("Error:")


def test_glob_files(tmp_path):
    from src.tools.registry import REGISTRY
    (tmp_path / "a.py").touch()
    (tmp_path / "b.txt").touch()
    result = REGISTRY["glob_files"].fn("*.py", str(tmp_path))
    assert "a.py" in result
    assert "b.txt" not in result


def test_grep_content(tmp_path):
    from src.tools.registry import REGISTRY
    f = tmp_path / "src.py"
    f.write_text("def hello():\n    pass\n")
    result = REGISTRY["grep_content"].fn("def ", str(tmp_path / "*.py"))
    assert "hello" in result
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/tools/test_file_ops.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.tools.file_ops'`

- [ ] **Step 3: Implement src/tools/file_ops.py**

```python
from __future__ import annotations
import glob as glob_module
import re
from pathlib import Path
from src.tools.registry import register


@register("read_file", {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read the contents of a file and return as a string.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or relative file path"},
            },
            "required": ["path"],
        },
    },
})
def read_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except Exception as e:
        return f"Error: {e}"


@register("write_file", {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write content to a file, creating parent directories as needed.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to write"},
                "content": {"type": "string", "description": "Content to write"},
            },
            "required": ["path", "content"],
        },
    },
})
def write_file(path: str, content: str) -> str:
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return "OK"
    except Exception as e:
        return f"Error: {e}"


@register("edit_file", {
    "type": "function",
    "function": {
        "name": "edit_file",
        "description": "Replace a string in a file. replace_all controls whether all occurrences are replaced.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_str": {"type": "string", "description": "Exact string to find"},
                "new_str": {"type": "string", "description": "Replacement string"},
                "replace_all": {"type": "boolean", "default": False},
            },
            "required": ["path", "old_str", "new_str"],
        },
    },
})
def edit_file(path: str, old_str: str, new_str: str, replace_all: bool = False) -> str:
    try:
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        if old_str not in text:
            return f"Error: string not found in {path}"
        updated = text.replace(old_str, new_str) if replace_all else text.replace(old_str, new_str, 1)
        p.write_text(updated, encoding="utf-8")
        return "OK"
    except Exception as e:
        return f"Error: {e}"


@register("glob_files", {
    "type": "function",
    "function": {
        "name": "glob_files",
        "description": "Find files matching a glob pattern. Returns newline-separated list of paths.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern e.g. '**/*.py'"},
                "directory": {"type": "string", "description": "Root directory (default: cwd)", "default": "."},
            },
            "required": ["pattern"],
        },
    },
})
def glob_files(pattern: str, directory: str = ".") -> str:
    try:
        matches = glob_module.glob(pattern, root_dir=directory, recursive=True)
        return "\n".join(sorted(matches)) if matches else "No matches"
    except Exception as e:
        return f"Error: {e}"


@register("grep_content", {
    "type": "function",
    "function": {
        "name": "grep_content",
        "description": "Search file contents by regex pattern. Returns matching lines with file:line format.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regex pattern"},
                "path": {"type": "string", "description": "File path or glob pattern (e.g. 'src/**/*.py')", "default": "**/*"},
            },
            "required": ["pattern"],
        },
    },
})
def grep_content(pattern: str, path: str = "**/*") -> str:
    try:
        regex = re.compile(pattern)
        files = glob_module.glob(path, recursive=True) if "*" in path else [path]
        results = []
        for fp in files:
            try:
                for i, line in enumerate(Path(fp).read_text(encoding="utf-8").splitlines(), 1):
                    if regex.search(line):
                        results.append(f"{fp}:{i}: {line}")
            except (IsADirectoryError, PermissionError):
                continue
        return "\n".join(results) if results else "No matches"
    except Exception as e:
        return f"Error: {e}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/tools/test_file_ops.py -v
```

Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add src/tools/file_ops.py tests/tools/test_file_ops.py
git commit -m "feat: file operation tools (read, write, edit, glob, grep)"
```

---

## Task 5: Bash Tool

**Files:**
- Create: `src/tools/bash.py`
- Create: `tests/tools/test_bash.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/tools/test_bash.py
import pytest


@pytest.fixture(autouse=True)
def _import_tools():
    import src.tools.bash  # noqa


def test_bash_echo():
    from src.tools.registry import REGISTRY
    result = REGISTRY["bash"].fn("echo hello")
    assert "hello" in result


def test_bash_stderr_included():
    from src.tools.registry import REGISTRY
    result = REGISTRY["bash"].fn("echo err >&2")
    assert "err" in result


def test_bash_exit_code_nonzero():
    from src.tools.registry import REGISTRY
    result = REGISTRY["bash"].fn("exit 1")
    assert "1" in result


def test_bash_timeout():
    from src.tools.registry import REGISTRY
    result = REGISTRY["bash"].fn("sleep 10", timeout=1)
    assert "timed out" in result.lower() or "Error" in result
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/tools/test_bash.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.tools.bash'`

- [ ] **Step 3: Implement src/tools/bash.py**

```python
from __future__ import annotations
import subprocess
from src.tools.registry import register


@register("bash", {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Execute a shell command and return stdout + stderr. Use sparingly.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (default 30)", "default": 30},
            },
            "required": ["command"],
        },
    },
})
def bash(command: str, timeout: int = 30) -> str:
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout
        if result.stderr:
            output += result.stderr
        if result.returncode != 0:
            output += f"\nExit code {result.returncode}"
        return output.strip() or "OK (no output)"
    except subprocess.TimeoutExpired:
        return f"Error: command timed out after {timeout}s"
    except Exception as e:
        return f"Error: {e}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/tools/test_bash.py -v
```

Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/tools/bash.py tests/tools/test_bash.py
git commit -m "feat: bash tool with timeout"
```

---

## Task 6: Web Tools

**Files:**
- Create: `src/tools/web.py`
- Create: `tests/tools/test_web.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/tools/test_web.py
import pytest
import respx
import httpx


@pytest.fixture(autouse=True)
def _import_tools():
    import src.tools.web  # noqa


@respx.mock
def test_web_fetch():
    from src.tools.registry import REGISTRY
    respx.get("https://example.com").mock(return_value=httpx.Response(200, text="<h1>Hello</h1>"))
    result = REGISTRY["web_fetch"].fn("https://example.com")
    assert "Hello" in result


@respx.mock
def test_web_fetch_error():
    from src.tools.registry import REGISTRY
    respx.get("https://bad.example").mock(return_value=httpx.Response(404, text="not found"))
    result = REGISTRY["web_fetch"].fn("https://bad.example")
    assert "404" in result or "Error" in result


@respx.mock
def test_web_search(monkeypatch):
    from src.tools.registry import REGISTRY
    from src.config import Config
    cfg = Config()
    # Patch Config.load() since web_search calls it directly each invocation
    monkeypatch.setattr("src.tools.web.Config", lambda: cfg)

    mock_response = {
        "results": [
            {"title": "Python Docs", "url": "https://docs.python.org", "content": "Official docs"},
        ]
    }
    respx.get(f"{cfg.searxng.base_url}/search").mock(
        return_value=httpx.Response(200, json=mock_response)
    )
    result = REGISTRY["web_search"].fn("python", 3)
    assert "Python Docs" in result
    assert "https://docs.python.org" in result


@respx.mock
def test_web_search_no_results(monkeypatch):
    from src.tools.registry import REGISTRY
    from src.config import Config
    cfg = Config()
    monkeypatch.setattr("src.tools.web.Config", lambda: cfg)

    respx.get(f"{cfg.searxng.base_url}/search").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    result = REGISTRY["web_search"].fn("zzzzzznothing", 3)
    assert "no results" in result.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/tools/test_web.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.tools.web'`

- [ ] **Step 3: Implement src/tools/web.py**

```python
from __future__ import annotations
import httpx
from src.config import Config
from src.tools.registry import register

@register("web_fetch", {
    "type": "function",
    "function": {
        "name": "web_fetch",
        "description": "Fetch the content of a URL and return the response body as text.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to fetch"},
            },
            "required": ["url"],
        },
    },
})
def web_fetch(url: str) -> str:
    try:
        with httpx.Client(follow_redirects=True, timeout=30) as client:
            response = client.get(url)
            if response.status_code >= 400:
                return f"Error: HTTP {response.status_code} — {response.text[:200]}"
            return response.text
    except Exception as e:
        return f"Error: {e}"


@register("web_search", {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web via SearXNG and return top results.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "description": "Max results (default 5)", "default": 5},
            },
            "required": ["query"],
        },
    },
})
def web_search(query: str, limit: int = 5) -> str:
    _config = Config.load()  # load fresh — picks up any UI config changes
    try:
        with httpx.Client(timeout=15) as client:
            response = client.get(
                f"{_config.searxng.base_url}/search",
                params={"q": query, "format": "json", "pageno": 1},
            )
            response.raise_for_status()
            data = response.json()

        results = data.get("results", [])[:limit]
        if not results:
            return "No results found."

        lines = []
        for r in results:
            title = r.get("title", "")
            url = r.get("url", "")
            snippet = r.get("content", r.get("snippet", ""))
            lines.append(f"**{title}**\n{url}\n{snippet}")
        return "\n\n".join(lines)
    except Exception as e:
        return f"Error: {e}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/tools/test_web.py -v
```

Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/tools/web.py tests/tools/test_web.py
git commit -m "feat: web tools (web_fetch, web_search via SearXNG)"
```

---

## Task 7: Memory Tools (Qdrant)

**Files:**
- Create: `src/tools/memory.py`
- Create: `tests/tools/test_memory.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/tools/test_memory.py
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _import_tools():
    import src.tools.memory  # noqa


def test_qdrant_store_returns_ok():
    from src.tools.registry import REGISTRY

    mock_embedding = [0.1] * 768
    mock_client = MagicMock()
    mock_client.collection_exists.return_value = True

    with patch("src.tools.memory._get_embedding", return_value=mock_embedding), \
         patch("src.tools.memory._get_client", return_value=mock_client):
        result = REGISTRY["qdrant_store"].fn("test content", "nuntius", '{"source": "test"}')

    assert result == "OK"
    mock_client.upsert.assert_called_once()


def test_qdrant_store_creates_collection_if_missing():
    from src.tools.registry import REGISTRY

    mock_embedding = [0.1] * 768
    mock_client = MagicMock()
    mock_client.collection_exists.return_value = False

    with patch("src.tools.memory._get_embedding", return_value=mock_embedding), \
         patch("src.tools.memory._get_client", return_value=mock_client):
        REGISTRY["qdrant_store"].fn("hello", "new_collection", "{}")

    mock_client.create_collection.assert_called_once()


def test_qdrant_search_returns_results():
    from src.tools.registry import REGISTRY

    mock_embedding = [0.1] * 768
    mock_hit = MagicMock()
    mock_hit.score = 0.95
    mock_hit.payload = {"content": "relevant doc", "source": "test"}
    mock_client = MagicMock()
    mock_client.search.return_value = [mock_hit]

    with patch("src.tools.memory._get_embedding", return_value=mock_embedding), \
         patch("src.tools.memory._get_client", return_value=mock_client):
        result = REGISTRY["qdrant_search"].fn("query", "nuntius", 5)

    assert "relevant doc" in result
    assert "0.95" in result


def test_qdrant_search_no_results():
    from src.tools.registry import REGISTRY

    mock_embedding = [0.1] * 768
    mock_client = MagicMock()
    mock_client.search.return_value = []

    with patch("src.tools.memory._get_embedding", return_value=mock_embedding), \
         patch("src.tools.memory._get_client", return_value=mock_client):
        result = REGISTRY["qdrant_search"].fn("nothing", "nuntius", 5)

    assert "no results" in result.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/tools/test_memory.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.tools.memory'`

- [ ] **Step 3: Implement src/tools/memory.py**

```python
from __future__ import annotations
import json
import uuid
import httpx
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from src.config import Config
from src.tools.registry import register

def _get_client() -> QdrantClient:
    # Load fresh config each time — picks up UI config changes without restart
    cfg = Config.load()
    return QdrantClient(url=cfg.qdrant.base_url)


def _get_embedding(text: str) -> list[float]:
    # Load fresh config each time
    cfg = Config.load()
    # Use /api/embed (current) not /api/embeddings (deprecated)
    # Field is "input" not "prompt"; response is "embeddings[0]" not "embedding"
    with httpx.Client(timeout=30) as client:
        response = client.post(
            f"{cfg.ollama.base_url}/api/embed",
            json={"model": cfg.qdrant.embed_model, "input": text},
        )
        response.raise_for_status()
        return response.json()["embeddings"][0]


@register("qdrant_store", {
    "type": "function",
    "function": {
        "name": "qdrant_store",
        "description": "Store a document in Qdrant with vector embeddings for later semantic search.",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Text content to store"},
                "collection": {"type": "string", "description": "Collection name (default: nuntius)"},
                "metadata": {"type": "string", "description": "JSON string of extra metadata fields", "default": "{}"},
            },
            "required": ["content"],
        },
    },
})
def qdrant_store(content: str, collection: str = "", metadata: str = "{}") -> str:
    try:
        cfg = Config.load()
        coll = collection or cfg.qdrant.default_collection
        extra = json.loads(metadata) if metadata else {}
        embedding = _get_embedding(content)
        client = _get_client()

        if not client.collection_exists(coll):
            client.create_collection(
                collection_name=coll,
                vectors_config=VectorParams(size=len(embedding), distance=Distance.COSINE),
            )

        point = PointStruct(
            id=str(uuid.uuid4()),
            vector=embedding,
            payload={"content": content, **extra},
        )
        client.upsert(collection_name=coll, points=[point])
        return "OK"
    except Exception as e:
        return f"Error: {e}"


@register("qdrant_search", {
    "type": "function",
    "function": {
        "name": "qdrant_search",
        "description": "Semantic search in a Qdrant collection. Returns top matching documents.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query text"},
                "collection": {"type": "string", "description": "Collection to search (default: nuntius)"},
                "limit": {"type": "integer", "description": "Max results (default 5)", "default": 5},
            },
            "required": ["query"],
        },
    },
})
def qdrant_search(query: str, collection: str = "", limit: int = 5) -> str:
    try:
        cfg = Config.load()
        coll = collection or cfg.qdrant.default_collection
        embedding = _get_embedding(query)
        client = _get_client()
        hits = client.search(collection_name=coll, query_vector=embedding, limit=limit)

        if not hits:
            return "No results found."

        lines = []
        for hit in hits:
            score = round(hit.score, 4)
            content = hit.payload.get("content", "")
            lines.append(f"[score={score}] {content}")
        return "\n\n".join(lines)
    except Exception as e:
        return f"Error: {e}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/tools/test_memory.py -v
```

Expected: 4 passed

- [ ] **Step 5: Update src/tools/__init__.py — remove try/except guard**

```python
# src/tools/__init__.py
from src.tools import file_ops, bash, web, memory  # noqa: F401 — trigger registration
from src.tools.registry import REGISTRY, get_enabled_tools

__all__ = ["REGISTRY", "get_enabled_tools"]
```

- [ ] **Step 6: Run all tool + registry tests**

```bash
pytest tests/ -v
```

Expected: all tests pass

- [ ] **Step 7: Commit**

```bash
git add src/tools/memory.py tests/tools/test_memory.py src/tools/__init__.py
git commit -m "feat: Qdrant memory tools (qdrant_store, qdrant_search)"
```

---

## Task 8: Agentic Loop

**Files:**
- Create: `src/agent.py`
- Create: `tests/test_agent.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_agent.py
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from src.config import Config


def make_response(content="", tool_calls=None):
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []
    resp = MagicMock()
    resp.message = msg
    return resp


@pytest.mark.asyncio
async def test_agent_no_tools_returns_content():
    from src.agent import run_agent_loop
    cfg = Config()

    with patch("src.agent.ollama.AsyncClient") as MockClient:
        client = AsyncMock()
        MockClient.return_value = client
        client.chat = AsyncMock(return_value=make_response(content="Paris"))

        result = await run_agent_loop(
            prompt="What is the capital of France?",
            model="llama3.1",
            enabled_tools=[],
            max_iterations=5,
            system_prompt="",
            config=cfg,
        )

    assert result == "Paris"


@pytest.mark.asyncio
async def test_agent_executes_tool_call():
    from src.agent import run_agent_loop
    from src.tools.registry import ToolDef
    cfg = Config()

    call = MagicMock()
    call.function.name = "read_file"
    call.function.arguments = {"path": "/tmp/test.txt"}

    seq = [
        make_response(tool_calls=[call]),
        make_response(content="File says hello"),
    ]

    mock_tool = ToolDef(
        name="read_file",
        fn=lambda path: "hello",
        schema={},
    )

    with patch("src.agent.ollama.AsyncClient") as MockClient:
        client = AsyncMock()
        MockClient.return_value = client
        client.chat = AsyncMock(side_effect=seq)

        result = await run_agent_loop(
            prompt="Read /tmp/test.txt",
            model="llama3.1",
            enabled_tools=[mock_tool],
            max_iterations=5,
            system_prompt="",
            config=cfg,
        )

    assert result == "File says hello"
    assert client.chat.call_count == 2


@pytest.mark.asyncio
async def test_agent_arguments_as_json_string():
    """Ollama SDK may return tool arguments as a JSON string — must be parsed."""
    from src.agent import run_agent_loop
    from src.tools.registry import ToolDef
    cfg = Config()

    call = MagicMock()
    call.function.name = "read_file"
    call.function.arguments = '{"path": "/tmp/test.txt"}'  # string, not dict

    seq = [
        make_response(tool_calls=[call]),
        make_response(content="Parsed correctly"),
    ]

    mock_tool = ToolDef(name="read_file", fn=lambda path: "hello", schema={})

    with patch("src.agent.ollama.AsyncClient") as MockClient:
        client = AsyncMock()
        MockClient.return_value = client
        client.chat = AsyncMock(side_effect=seq)

        result = await run_agent_loop(
            prompt="Read file",
            model="llama3.1",
            enabled_tools=[mock_tool],
            max_iterations=5,
            system_prompt="",
            config=cfg,
        )

    assert result == "Parsed correctly"


@pytest.mark.asyncio
async def test_agent_max_iterations_guard():
    from src.agent import run_agent_loop
    from src.tools.registry import ToolDef
    cfg = Config()

    call = MagicMock()
    call.function.name = "read_file"
    call.function.arguments = {"path": "/tmp/x"}

    mock_tool = ToolDef(name="read_file", fn=lambda path: "x", schema={})

    with patch("src.agent.ollama.AsyncClient") as MockClient:
        client = AsyncMock()
        MockClient.return_value = client
        client.chat = AsyncMock(return_value=make_response(tool_calls=[call]))

        result = await run_agent_loop(
            prompt="loop forever",
            model="llama3.1",
            enabled_tools=[mock_tool],
            max_iterations=3,
            system_prompt="",
            config=cfg,
        )

    assert "max iterations" in result.lower()
    assert client.chat.call_count == 3
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_agent.py -v
```

Expected: `ModuleNotFoundError: No module named 'src.agent'`

- [ ] **Step 3: Implement src/agent.py**

```python
from __future__ import annotations
import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
import ollama
from src.config import Config
from src.tools.registry import ToolDef

logger = logging.getLogger(__name__)
RUNS_LOG = Path(__file__).parent.parent / "logs" / "runs.jsonl"


async def run_agent_loop(
    prompt: str,
    model: str,
    enabled_tools: list[ToolDef],
    max_iterations: int,
    system_prompt: str,
    config: Config,
) -> str:
    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    tool_schemas = [t.schema for t in enabled_tools]
    tool_map = {t.name: t.fn for t in enabled_tools}

    client = ollama.AsyncClient(host=config.ollama.base_url)
    start = time.monotonic()
    iterations = 0
    last_content = ""

    for _ in range(max_iterations):
        iterations += 1
        kwargs: dict = {"model": model, "messages": messages, "stream": False}
        if tool_schemas:
            kwargs["tools"] = tool_schemas

        try:
            response = await client.chat(**kwargs)
        except Exception as e:
            _log_run(prompt, model, "error", iterations, start, str(e))
            return f"Error: Ollama request failed — {e}"
        msg = response.message
        last_content = msg.content or ""

        if not msg.tool_calls:
            _log_run(prompt, model, "ok", iterations, start, last_content)
            return last_content

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            fn_name = tc.function.name
            raw_args = tc.function.arguments or {}
            # Ollama SDK may return arguments as a JSON string — parse if needed
            if isinstance(raw_args, str):
                try:
                    fn_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    fn_args = {}
            else:
                fn_args = raw_args
            fn = tool_map.get(fn_name)
            if fn is None:
                tool_result = f"Error: unknown tool {fn_name!r}"
            else:
                try:
                    # Run sync tools in a thread to avoid blocking the event loop
                    tool_result = await asyncio.to_thread(fn, **fn_args)
                    if not isinstance(tool_result, str):
                        try:
                            tool_result = json.dumps(tool_result)
                        except (TypeError, ValueError):
                            tool_result = str(tool_result)
                except TypeError as e:
                    tool_result = f"Error: bad arguments for {fn_name!r}: {e}"
                except Exception as e:
                    tool_result = f"Error: {e}"

            # Truncate large tool outputs to avoid context window overflow
            if len(tool_result) > 8000:
                tool_result = tool_result[:8000] + f"\n[truncated — {len(tool_result)} chars total]"
            logger.debug("tool %s(%s) → %s", fn_name, fn_args, tool_result[:80])
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": tool_result})

    result = f"[max iterations ({max_iterations}) reached]\n\n{last_content}"
    _log_run(prompt, model, "max_iter", iterations, start, last_content)
    return result


def _log_run(prompt: str, model: str, status: str, iterations: int, start: float, result: str) -> None:
    try:
        RUNS_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": model,
            "prompt_snippet": prompt[:120],
            "status": status,
            "iterations": iterations,
            "duration_ms": int((time.monotonic() - start) * 1000),
            "result_snippet": result[:200],
        }
        with open(RUNS_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass  # logging must not crash the agent
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_agent.py -v
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/agent.py tests/test_agent.py
git commit -m "feat: Ollama agentic loop with tool execution and run logging"
```

---

## Task 9: MCP Server + Entrypoint

**Files:**
- Create: `src/server.py`
- Create: `src/__main__.py`

- [ ] **Step 1: Implement src/server.py**

```python
from __future__ import annotations
import asyncio
import logging
import sys
from mcp.server.fastmcp import FastMCP
from src.config import Config
from src.tools import REGISTRY, get_enabled_tools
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
        tools: List of tool names to enable e.g. ["web_search", "read_file"].
               Available: read_file, write_file, edit_file, glob_files, grep_content,
               bash, web_fetch, web_search, qdrant_search, qdrant_store
        max_iterations: Override max agentic loop iterations (0 = use config).
        system_prompt: Optional system prompt override.
    """
    # Load fresh config on each call — picks up UI changes (mtime-cached, ~0 cost if unchanged)
    cfg = Config.load()
    tools_list = tools if tools is not None else []
    resolved_model = cfg.resolve_model(model)
    enabled_tools = get_enabled_tools(
        enable_all=enable_all,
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
```

- [ ] **Step 2: Implement src/__main__.py**

```python
import os
import sys


def main():
    mode = os.environ.get("NUNTIUS_MODE", "mcp").lower()

    if mode == "mcp":
        from src.server import serve
        serve()
    elif mode == "ui":
        import uvicorn
        from src.config import Config
        from src.ui.server import create_app
        cfg = Config.load()
        app = create_app()
        uvicorn.run(app, host=cfg.ui.host, port=cfg.ui.port)
    else:
        print(f"Unknown NUNTIUS_MODE={mode!r}. Use 'mcp' or 'ui'.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Inspect MCP tools with mcp dev**

```bash
cd /home/adm1n/claude/nuntius-mcp
mcp dev src/server.py
```

Expected: Inspector opens. Click "List Tools" — shows `run_agent` with all 6 parameters.

- [ ] **Step 4: Commit**

```bash
git add src/server.py src/__main__.py
git commit -m "feat: FastMCP stdio server with run_agent tool"
```

---

## Task 10: Claude Code Registration

**Files:**
- Modify: `~/.claude/settings.json`

- [ ] **Step 1: Add nuntius to Claude Code MCP servers**

Open `~/.claude/settings.json` and add the `nuntius` entry under `mcpServers`:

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

- [ ] **Step 2: Restart Claude Code and verify**

In a new Claude Code session run `/mcp`. Expected: `nuntius` listed with status `connected`.

- [ ] **Step 3: Live smoke test**

```
Use the nuntius run_agent tool with prompt="What is 2 + 2?" model="" enable_all=false
```

Expected: Ollama responds with "4" or equivalent.

- [ ] **Step 4: Commit**

```bash
cd /home/adm1n/claude/nuntius-mcp
git add .
git commit -m "chore: Claude Code MCP integration verified"
```

---

## Task 11: Web UI — Server + Routes

**Files:**
- Create: `src/ui/server.py`
- Create: `src/ui/routes.py`

- [ ] **Step 1: Implement src/ui/server.py**

```python
from __future__ import annotations
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates


def create_app() -> FastAPI:
    app = FastAPI(title="nuntius-mcp UI", docs_url=None, redoc_url=None)
    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    from src.ui import routes
    app.include_router(routes.router)
    return app
```

- [ ] **Step 2: Implement src/ui/routes.py**

```python
from __future__ import annotations
import json
import tomllib
import tomli_w
from pathlib import Path
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from src.config import Config

router = APIRouter()
TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")
CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "config.toml"
RUNS_LOG = Path(__file__).parent.parent.parent / "logs" / "runs.jsonl"


def _load_raw() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "rb") as f:
            return tomllib.load(f)
    return {}


def _save_raw(data: dict) -> None:
    import os, tempfile
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write: write to temp file then rename to prevent partial reads
    with tempfile.NamedTemporaryFile("wb", dir=CONFIG_PATH.parent, delete=False, suffix=".tmp") as tmp:
        tomli_w.dump(data, tmp)
        tmp_path = tmp.name
    os.replace(tmp_path, CONFIG_PATH)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    runs = []
    if RUNS_LOG.exists():
        for line in RUNS_LOG.read_text().splitlines()[-50:]:
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    runs.reverse()
    return TEMPLATES.TemplateResponse("dashboard.html", {"request": request, "runs": runs})


@router.get("/models", response_class=HTMLResponse)
async def models_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    return TEMPLATES.TemplateResponse("models.html", {
        "request": request,
        "default": cfg.models.default,
        "aliases": cfg.models.aliases,
    })


@router.post("/models/save")
async def models_save(request: Request):
    form = await request.form()
    data = _load_raw()
    data.setdefault("models", {})
    data["models"]["default"] = form.get("default", "gpt")
    aliases = {}
    keys = [k for k in form.keys() if k.startswith("alias_name_")]
    for key in keys:
        idx = key.removeprefix("alias_name_")
        alias_name = form.get(key, "").strip()
        alias_value = form.get(f"alias_value_{idx}", "").strip()
        if alias_name and alias_value:
            aliases[alias_name] = alias_value
    data["models"]["aliases"] = aliases
    _save_raw(data)
    return RedirectResponse("/models", status_code=303)


@router.get("/tools", response_class=HTMLResponse)
async def tools_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    all_tools = [
        "read_file", "write_file", "edit_file", "glob_files", "grep_content",
        "bash", "web_fetch", "web_search", "qdrant_search", "qdrant_store",
    ]
    return TEMPLATES.TemplateResponse("tools.html", {
        "request": request,
        "all_tools": all_tools,
        "enable_all": cfg.tools.enable_all,
        "allowed": cfg.tools.allowed,
    })


@router.post("/tools/save")
async def tools_save(request: Request):
    form = await request.form()
    data = _load_raw()
    enable_all = form.get("enable_all") == "on"
    allowed = [v for k, v in form.multi_items() if k == "allowed"]
    data["tools"] = {"enable_all": enable_all, "allowed": allowed}
    _save_raw(data)
    return RedirectResponse("/tools", status_code=303)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    return TEMPLATES.TemplateResponse("settings.html", {"request": request, "cfg": cfg})


@router.post("/settings/save")
async def settings_save(
    ollama_url: str = Form(...),
    qdrant_url: str = Form(...),
    qdrant_embed_model: str = Form(...),
    searxng_url: str = Form(...),
    max_iterations: int = Form(...),
    log_level: str = Form(...),
    ui_port: int = Form(...),
):
    data = _load_raw()
    data.setdefault("ollama", {})["base_url"] = ollama_url
    data.setdefault("qdrant", {})["base_url"] = qdrant_url
    data["qdrant"]["embed_model"] = qdrant_embed_model
    data.setdefault("searxng", {})["base_url"] = searxng_url
    data.setdefault("server", {})["max_iterations"] = max_iterations
    data["server"]["log_level"] = log_level
    data.setdefault("ui", {})["port"] = ui_port
    _save_raw(data)
    return RedirectResponse("/settings", status_code=303)
```

- [ ] **Step 3: Commit**

```bash
git add src/ui/server.py src/ui/routes.py
git commit -m "feat: UI FastAPI server and config routes"
```

---

## Task 12: Web UI Templates

**Files:**
- Create: `src/ui/templates/base.html`
- Create: `src/ui/templates/dashboard.html`
- Create: `src/ui/templates/models.html`
- Create: `src/ui/templates/tools.html`
- Create: `src/ui/templates/settings.html`
- Create: `src/ui/static/app.js`

- [ ] **Step 1: Create base.html**

```html
<!-- src/ui/templates/base.html -->
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{% block title %}Nuntius{% endblock %} — nuntius-mcp</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script>tailwind.config = { darkMode: 'class' }</script>
  <script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3.14.3/dist/cdn.min.js"></script>
  <script src="https://unpkg.com/htmx.org@1.9.12"></script>
  <style>
    body { background: #0f1117; color: #e2e8f0; font-family: system-ui, sans-serif; }
  </style>
</head>
<body class="min-h-screen">
  <nav class="border-b border-slate-700 px-6 py-3 flex items-center gap-1">
    <span class="font-bold text-indigo-400 mr-4 text-sm tracking-wide">NUNTIUS</span>
    {% set links = [('/', 'Dashboard'), ('/models', 'Models'), ('/tools', 'Tools'), ('/settings', 'Settings')] %}
    {% for href, label in links %}
    <a href="{{ href }}"
       class="px-3 py-1.5 rounded text-sm transition-colors
              {% if request.url.path == href %}bg-slate-700 text-white{% else %}text-slate-400 hover:text-white hover:bg-slate-800{% endif %}">
      {{ label }}
    </a>
    {% endfor %}
  </nav>
  <main class="max-w-4xl mx-auto px-6 py-8">
    {% block content %}{% endblock %}
  </main>
</body>
</html>
```

- [ ] **Step 2: Create dashboard.html**

```html
<!-- src/ui/templates/dashboard.html -->
{% extends "base.html" %}
{% block title %}Dashboard{% endblock %}
{% block content %}
<h1 class="text-xl font-semibold mb-6 text-slate-100">Recent Runs</h1>
{% if runs %}
<div class="space-y-2">
  {% for run in runs %}
  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4">
    <div class="flex items-start justify-between gap-4">
      <div class="flex-1 min-w-0">
        <p class="text-slate-100 text-sm font-mono truncate">{{ run.prompt_snippet }}</p>
        <p class="text-slate-500 text-xs mt-1 truncate">{{ run.result_snippet }}</p>
      </div>
      <div class="text-right text-xs shrink-0 space-y-0.5">
        <div class="font-mono text-indigo-400">{{ run.model }}</div>
        <div class="text-slate-500">{{ run.iterations }} iter · {{ run.duration_ms }}ms</div>
        <div class="{% if run.status == 'ok' %}text-green-400{% else %}text-yellow-400{% endif %}">{{ run.status }}</div>
        <div class="text-slate-600">{{ run.timestamp[:19].replace('T', ' ') }}</div>
      </div>
    </div>
  </div>
  {% endfor %}
</div>
{% else %}
<div class="bg-slate-800 border border-slate-700 rounded-lg p-6 text-slate-500 text-sm">
  No runs yet. Call <code class="text-indigo-400 bg-slate-900 px-1 rounded">run_agent</code> from Claude Code to see results here.
</div>
{% endif %}
{% endblock %}
```

- [ ] **Step 3: Create models.html**

```html
<!-- src/ui/templates/models.html -->
{% extends "base.html" %}
{% block title %}Models{% endblock %}
{% block content %}
<h1 class="text-xl font-semibold mb-6 text-slate-100">Model Aliases</h1>
<form method="post" action="/models/save" x-data="{ rows: {{ aliases | length }}, nextIdx: {{ aliases | length + 1 }} }">
  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4 mb-4">
    <label class="block text-xs text-slate-400 mb-1">Default Model</label>
    <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 w-64 text-sm focus:outline-none focus:border-indigo-500"
           type="text" name="default" value="{{ default }}" />
    <p class="text-xs text-slate-600 mt-1">Used when no model is specified in run_agent.</p>
  </div>

  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4 mb-4">
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-sm font-medium text-slate-300">Aliases</h2>
      <button type="button"
              class="text-xs bg-indigo-600 hover:bg-indigo-500 text-white px-3 py-1 rounded transition-colors"
              @click="rows++; nextIdx++; $refs.tbody.insertAdjacentHTML('beforeend', rowHtml(nextIdx))">
        + Add
      </button>
    </div>
    <div x-ref="tbody" class="space-y-2" id="alias-rows">
      {% for name, value in aliases.items() %}
      <div class="flex gap-2 items-center">
        <input class="bg-slate-900 border border-slate-600 rounded px-2 py-1.5 text-slate-100 font-mono text-sm flex-1 focus:outline-none focus:border-indigo-500"
               type="text" name="alias_name_{{ loop.index }}" value="{{ name }}" placeholder="alias" />
        <span class="text-slate-600 text-xs">→</span>
        <input class="bg-slate-900 border border-slate-600 rounded px-2 py-1.5 text-slate-100 font-mono text-sm flex-1 focus:outline-none focus:border-indigo-500"
               type="text" name="alias_value_{{ loop.index }}" value="{{ value }}" placeholder="model:tag" />
        <button type="button" class="text-slate-500 hover:text-red-400 text-sm px-2" onclick="this.closest('div').remove()">✕</button>
      </div>
      {% endfor %}
    </div>
  </div>

  <button type="submit" class="bg-indigo-600 hover:bg-indigo-500 text-white text-sm px-4 py-2 rounded transition-colors">Save</button>
</form>

<script>
function rowHtml(idx) {
  return `<div class="flex gap-2 items-center">
    <input class="bg-slate-900 border border-slate-600 rounded px-2 py-1.5 text-slate-100 font-mono text-sm flex-1 focus:outline-none focus:border-indigo-500"
           type="text" name="alias_name_${idx}" placeholder="alias" />
    <span class="text-slate-600 text-xs">→</span>
    <input class="bg-slate-900 border border-slate-600 rounded px-2 py-1.5 text-slate-100 font-mono text-sm flex-1 focus:outline-none focus:border-indigo-500"
           type="text" name="alias_value_${idx}" placeholder="model:tag" />
    <button type="button" class="text-slate-500 hover:text-red-400 text-sm px-2" onclick="this.closest('div').remove()">✕</button>
  </div>`;
}
</script>
{% endblock %}
```

- [ ] **Step 4: Create tools.html**

```html
<!-- src/ui/templates/tools.html -->
{% extends "base.html" %}
{% block title %}Tools{% endblock %}
{% block content %}
<h1 class="text-xl font-semibold mb-6 text-slate-100">Tool Defaults</h1>
<form method="post" action="/tools/save">
  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4 mb-4">
    <label class="flex items-center gap-3 cursor-pointer">
      <input type="checkbox" name="enable_all" class="w-4 h-4 accent-indigo-500"
             {% if enable_all %}checked{% endif %} />
      <span class="text-sm font-medium text-slate-200">Enable all tools by default</span>
    </label>
    <p class="text-xs text-slate-600 mt-1 ml-7">All tools enabled for every agent call unless restricted per-call.</p>
  </div>

  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4 mb-4">
    <h2 class="text-sm font-medium text-slate-300 mb-3">Allowed tools <span class="text-slate-600 font-normal">(when enable_all is off)</span></h2>
    <div class="grid grid-cols-2 gap-1">
      {% for tool in all_tools %}
      <label class="flex items-center gap-2 cursor-pointer px-3 py-2 rounded hover:bg-slate-700 transition-colors">
        <input type="checkbox" name="allowed" value="{{ tool }}" class="w-3.5 h-3.5 accent-indigo-500"
               {% if tool in allowed %}checked{% endif %} />
        <span class="font-mono text-sm text-slate-300">{{ tool }}</span>
        {% if tool == "bash" %}
        <span class="text-xs text-yellow-500 ml-auto">⚠ shell</span>
        {% endif %}
      </label>
      {% endfor %}
    </div>
  </div>

  <button type="submit" class="bg-indigo-600 hover:bg-indigo-500 text-white text-sm px-4 py-2 rounded transition-colors">Save</button>
</form>
{% endblock %}
```

- [ ] **Step 5: Create settings.html**

```html
<!-- src/ui/templates/settings.html -->
{% extends "base.html" %}
{% block title %}Settings{% endblock %}
{% block content %}
<h1 class="text-xl font-semibold mb-6 text-slate-100">Settings</h1>
<form method="post" action="/settings/save" class="space-y-4">
  <div class="bg-slate-800 border border-slate-700 rounded-lg p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
    <div>
      <label class="block text-xs text-slate-400 mb-1">Ollama Base URL</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-full focus:outline-none focus:border-indigo-500"
             type="text" name="ollama_url" value="{{ cfg.ollama.base_url }}" />
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">SearXNG Base URL</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-full focus:outline-none focus:border-indigo-500"
             type="text" name="searxng_url" value="{{ cfg.searxng.base_url }}" />
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">Qdrant Base URL</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-full focus:outline-none focus:border-indigo-500"
             type="text" name="qdrant_url" value="{{ cfg.qdrant.base_url }}" />
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">Qdrant Embed Model</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-full focus:outline-none focus:border-indigo-500"
             type="text" name="qdrant_embed_model" value="{{ cfg.qdrant.embed_model }}" />
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">Max Iterations</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-32 focus:outline-none focus:border-indigo-500"
             type="number" name="max_iterations" value="{{ cfg.server.max_iterations }}" min="1" max="100" />
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">Log Level</label>
      <select class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-32 focus:outline-none focus:border-indigo-500"
              name="log_level">
        {% for level in ["debug", "info", "warning", "error"] %}
        <option value="{{ level }}" {% if level == cfg.server.log_level %}selected{% endif %}>{{ level }}</option>
        {% endfor %}
      </select>
    </div>
    <div>
      <label class="block text-xs text-slate-400 mb-1">UI Port</label>
      <input class="bg-slate-900 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm w-32 focus:outline-none focus:border-indigo-500"
             type="number" name="ui_port" value="{{ cfg.ui.port }}" min="1024" max="65535" />
    </div>
  </div>
  <button type="submit" class="bg-indigo-600 hover:bg-indigo-500 text-white text-sm px-4 py-2 rounded transition-colors">Save</button>
</form>
{% endblock %}
```

- [ ] **Step 6: Create src/ui/static/app.js**

```javascript
// src/ui/static/app.js
// Shared Alpine.js utilities. Component logic is inlined in templates.
```

- [ ] **Step 7: Smoke-test UI**

```bash
cd /home/adm1n/claude/nuntius-mcp
NUNTIUS_MODE=ui python -m src
```

Open `http://localhost:7860`. Navigate all four pages. Verify no errors in browser console.

- [ ] **Step 8: Commit**

```bash
git add src/ui/templates/ src/ui/static/
git commit -m "feat: dark-mode web UI (dashboard, models, tools, settings)"
```

---

## Task 13: Docker Deployment

**Files:**
- Create: `Dockerfile`
- Create: `docker-compose.yml`

- [ ] **Step 1: Create Dockerfile**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN pip install uv --no-cache-dir

# Copy everything needed for install
COPY pyproject.toml .
COPY src/ ./src/

# Install dependencies
RUN uv pip install --system -e "." --no-cache

# Copy default config, templates, static assets; ensure logs dir exists
COPY config/ ./config/
RUN mkdir -p /app/logs

# Run as non-root user — important since bash tool can execute shell commands
RUN useradd -m -u 1000 nuntius && chown -R nuntius:nuntius /app
USER nuntius

ENV NUNTIUS_MODE=mcp

CMD ["python", "-m", "src"]
```

- [ ] **Step 2: Create docker-compose.yml**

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
    network_mode: "host"  # Linux only — gives container access to LAN services (Ollama, Qdrant, SearXNG)
    restart: unless-stopped

  nuntius-ui:
    build: .
    container_name: nuntius-ui
    env_file: .env
    environment:
      - NUNTIUS_MODE=ui
    volumes:
      - ./config:/app/config:rw
      - ./logs:/app/logs:rw
    network_mode: "host"  # Linux only — does not work on Docker Desktop (Mac/Windows)
    restart: unless-stopped
    profiles: ["ui"]
```

- [ ] **Step 3: Build image**

```bash
cd /home/adm1n/claude/nuntius-mcp
docker build -t nuntius-mcp .
```

Expected: Build completes with no errors.

- [ ] **Step 4: Start UI container**

```bash
cp .env.example .env
docker compose --profile ui up nuntius-ui -d
```

Expected: UI at `http://localhost:7860` — all pages load.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile docker-compose.yml
git commit -m "feat: Docker deployment (MCP + optional UI profile)"
```

---

## Task 14: End-to-End Verification

- [ ] **Step 1: Run full test suite**

```bash
cd /home/adm1n/claude/nuntius-mcp
pytest tests/ -v
```

Expected: all tests pass, 0 failures.

- [ ] **Step 2: Test via mcp dev — no tools**

```bash
mcp dev src/server.py
```

Call `run_agent` with `prompt="What is the capital of France?"`, `model=""`, `enable_all=false`.
Expected: Ollama responds with "Paris" or equivalent.

- [ ] **Step 3: Test via mcp dev — web search enabled**

Call `run_agent` with `prompt="Search for recent AI agent news and summarize top 3 results"`, `tools=["web_search"]`.
Expected: Ollama calls `web_search`, incorporates results, returns summary.

- [ ] **Step 4: Test via Claude Code**

In a Claude Code session:

```
Use the nuntius run_agent tool with:
  prompt = "List all .py files in /home/adm1n/claude/nuntius-mcp/src"
  tools = ["glob_files"]
```

Expected: Ollama calls `glob_files`, returns file listing.

- [ ] **Step 5: Verify UI shows run history**

Open `http://localhost:7860`. Dashboard should show the runs from steps 2-4.

- [ ] **Step 6: Final commit**

```bash
git add .
git commit -m "chore: end-to-end verification complete — nuntius-mcp v0.1.0"
```

from __future__ import annotations
import tomllib
from pathlib import Path
from pydantic import BaseModel

# Cache keyed by resolved path so multiple callers with different paths don't collide
_cache: dict[Path, tuple[float, "Config"]] = {}  # path -> (mtime, config)


class ServerConfig(BaseModel):
    log_level: str = "info"
    max_iterations: int = 20


class OllamaConfig(BaseModel):
    base_url: str = "http://10.0.0.10:11434"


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


class MCPConfig(BaseModel):
    exclude: list[str] = []   # opt-out: MCP server names to never proxy
    include: list[str] = []   # opt-in: if non-empty, only these servers are proxied


class Config(BaseModel):
    server: ServerConfig = ServerConfig()
    ollama: OllamaConfig = OllamaConfig()
    searxng: SearXNGConfig = SearXNGConfig()
    ui: UIConfig = UIConfig()
    models: ModelsConfig = ModelsConfig()
    tools: ToolsConfig = ToolsConfig()
    mcp: MCPConfig = MCPConfig()

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        if path is None:
            path = Path(__file__).parent.parent / "config" / "config.toml"
        path = path.resolve()  # normalise so /foo/../config and /config hash the same
        if not path.exists():
            return cls()
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return cls()
        cached = _cache.get(path)
        if cached is not None and cached[0] == mtime:
            return cached[1]
        with open(path, "rb") as f:
            data = tomllib.load(f)
        cfg = cls.model_validate(data)
        _cache[path] = (mtime, cfg)
        return cfg

    def resolve_model(self, model: str) -> str:
        if not model:
            model = self.models.default
        return self.models.aliases.get(model, model)

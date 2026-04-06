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
    cfg = Config.load(Path(__file__).parent.parent / "config" / "config.toml")
    assert cfg.resolve_model("gpt") == "gpt-oss:120b"

def test_resolve_model_raw_passthrough():
    cfg = Config.load(Path(__file__).parent.parent / "config" / "config.toml")
    assert cfg.resolve_model("qwen2.5:72b") == "qwen2.5:72b"

def test_resolve_model_empty_uses_default():
    cfg = Config.load(Path(__file__).parent.parent / "config" / "config.toml")
    resolved = cfg.resolve_model("")
    assert resolved == cfg.resolve_model(cfg.models.default)

# tests/test_registry.py
import pytest
import src.tools  # noqa: F401 — triggers __init__.py which imports file_ops + bash
from src.tools.registry import ToolDef, REGISTRY, get_enabled_tools


def test_registry_is_dict():
    assert isinstance(REGISTRY, dict)


def test_all_tool_names_present():
    # Only built-in tools registered at import time — MCP proxy tools are merged in at agent startup
    expected = {
        "read_file", "write_file", "edit_file", "glob_files", "grep_content",
        "bash",
    }
    assert expected.issubset(set(REGISTRY.keys()))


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
    assert len(tools) >= 6  # at least 5 file_ops + bash; REGISTRY may contain additional tools


def test_get_enabled_tools_granular():
    tools = get_enabled_tools(enable_all=False, tools_list=["glob_files", "read_file"], config_allowed=[])
    names = [t.name for t in tools]
    assert "glob_files" in names
    assert "read_file" in names
    assert "bash" not in names


def test_get_enabled_tools_config_defaults():
    tools = get_enabled_tools(enable_all=False, tools_list=[], config_allowed=["read_file"])
    names = [t.name for t in tools]
    assert names == ["read_file"]


def test_get_enabled_tools_unknown_name_skipped():
    tools = get_enabled_tools(enable_all=False, tools_list=["nonexistent"], config_allowed=[])
    assert tools == []


def test_get_enabled_tools_server_prefix():
    """tools_list accepts MCP server name prefixes — enables all tools from that server."""
    from src.tools.registry import ToolDef
    REGISTRY["myserver__my_tool"] = ToolDef(name="myserver__my_tool", fn=lambda: None, schema={"type": "function", "function": {"name": "myserver__my_tool", "parameters": {}}})
    try:
        tools = get_enabled_tools(enable_all=False, tools_list=["myserver"], config_allowed=[])
        assert "myserver__my_tool" in [t.name for t in tools]
    finally:
        REGISTRY.pop("myserver__my_tool", None)

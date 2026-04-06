# tests/tools/test_mcp_proxy.py
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def _make_session_ctx(mock_session: AsyncMock) -> AsyncMock:
    """Wrap a mock session as an async context manager (mirrors ClientSession as 'async with')."""
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


def _make_stdio_ctx(read=None, write=None) -> AsyncMock:
    """Return a mock async context manager for stdio_client yielding (read, write)."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=(read or AsyncMock(), write or AsyncMock()))
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


async def test_discover_tools_returns_tool_defs():
    """discover_tools returns ToolDefs with server__tool naming."""
    from src.tools.mcp_proxy import discover_tools

    mock_tool = MagicMock()
    mock_tool.name = "browser_screenshot"
    mock_tool.description = "Take a screenshot"
    mock_tool.inputSchema = {"type": "object", "properties": {}}

    mock_session = AsyncMock()
    mock_session.list_tools = AsyncMock(return_value=MagicMock(tools=[mock_tool]))
    mock_session.initialize = AsyncMock()

    with patch("src.tools.mcp_proxy._read_mcp_configs", return_value={"playwright": {"command": "npx", "args": ["playwright-mcp"]}}), \
         patch("src.tools.mcp_proxy.ClientSession", return_value=_make_session_ctx(mock_session)), \
         patch("src.tools.mcp_proxy.stdio_client", return_value=_make_stdio_ctx()):

        tools = await discover_tools()

    names = [t.name for t in tools]
    assert "playwright__browser_screenshot" in names


async def test_discover_tools_excludes_ollama_mcp():
    """ollama-mcp is always excluded to prevent recursion."""
    from src.tools.mcp_proxy import discover_tools

    mock_session = AsyncMock()
    mock_session.list_tools = AsyncMock(return_value=MagicMock(tools=[]))
    mock_session.initialize = AsyncMock()

    call_count = 0

    def counting_client_session(*args):
        nonlocal call_count
        call_count += 1
        return _make_session_ctx(mock_session)

    with patch("src.tools.mcp_proxy._read_mcp_configs", return_value={
        "ollama-mcp": {"command": "python", "args": ["-m", "src"]},
        "searxng": {"command": "npx", "args": ["searxng-mcp"]},
    }), patch("src.tools.mcp_proxy.ClientSession", side_effect=counting_client_session), \
       patch("src.tools.mcp_proxy.stdio_client", return_value=_make_stdio_ctx()):
        await discover_tools()

    # Only searxng should have opened a session — ollama-mcp skipped before session creation
    assert call_count == 1


async def test_call_mcp_tool_returns_text():
    """Tool callables forward to MCP server and return text content."""
    from src.tools.mcp_proxy import discover_tools

    mock_tool = MagicMock()
    mock_tool.name = "search"
    mock_tool.description = "Search"
    mock_tool.inputSchema = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    content_item = MagicMock()
    content_item.text = "result text"
    mock_call_result = MagicMock()
    mock_call_result.content = [content_item]

    mock_session = AsyncMock()
    mock_session.list_tools = AsyncMock(return_value=MagicMock(tools=[mock_tool]))
    mock_session.call_tool = AsyncMock(return_value=mock_call_result)
    mock_session.initialize = AsyncMock()

    with patch("src.tools.mcp_proxy._read_mcp_configs", return_value={"searxng": {"command": "npx", "args": []}}), \
         patch("src.tools.mcp_proxy.ClientSession", return_value=_make_session_ctx(mock_session)), \
         patch("src.tools.mcp_proxy.stdio_client", return_value=_make_stdio_ctx()):

        tools = await discover_tools()

    searxng_search = next(t for t in tools if t.name == "searxng__search")

    # For the call_tool invocation, need fresh session mock with call_tool
    with patch("src.tools.mcp_proxy.ClientSession", return_value=_make_session_ctx(mock_session)), \
         patch("src.tools.mcp_proxy.stdio_client", return_value=_make_stdio_ctx()):
        result = await searxng_search.fn(query="python")

    assert result == "result text"


async def test_discover_tools_server_failure_skipped():
    """A server that fails to connect is skipped; others still discovered."""
    from src.tools.mcp_proxy import discover_tools

    bad_session = AsyncMock()
    bad_session.initialize = AsyncMock(side_effect=RuntimeError("connect failed"))

    good_session = AsyncMock()
    good_session.initialize = AsyncMock()
    good_session.list_tools = AsyncMock(return_value=MagicMock(tools=[]))

    sessions = [bad_session, good_session]
    idx = 0

    def next_session_ctx(*args):
        nonlocal idx
        s = sessions[idx]
        idx += 1
        return _make_session_ctx(s)

    def stdio_factory(params):
        return _make_stdio_ctx()

    configs = {"bad": {"command": "bad"}, "good": {"command": "good"}}

    with patch("src.tools.mcp_proxy._read_mcp_configs", return_value=configs), \
         patch("src.tools.mcp_proxy.ClientSession", side_effect=next_session_ctx), \
         patch("src.tools.mcp_proxy.stdio_client", side_effect=stdio_factory):
        tools = await discover_tools()  # should not raise

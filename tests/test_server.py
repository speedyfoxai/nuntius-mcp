# tests/test_server.py
import pytest
from unittest.mock import AsyncMock, patch


async def test_run_agent_returns_result():
    """run_agent resolves model, calls run_agent_loop, returns result."""
    from src.server import run_agent

    with patch("src.server.run_agent_loop", new=AsyncMock(return_value="42")) as mock_loop, \
         patch("src.server.discover_tools", new=AsyncMock(return_value=[])), \
         patch("src.server.get_enabled_tools", return_value=[]):
        result = await run_agent(prompt="What is 6 x 7?", model="gpt")

    assert result == "42"
    mock_loop.assert_awaited_once()


async def test_run_agent_timeout_returns_message():
    """run_agent catches asyncio.TimeoutError and returns a timeout message."""
    import asyncio
    from src.server import run_agent

    with patch("src.server.run_agent_loop", new=AsyncMock(side_effect=asyncio.TimeoutError)), \
         patch("src.server.discover_tools", new=AsyncMock(return_value=[])), \
         patch("src.server.get_enabled_tools", return_value=[]):
        result = await run_agent(prompt="hang forever", model="gpt")

    assert "timed out" in result.lower()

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

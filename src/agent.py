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
    tool_map_full = {t.name: t for t in enabled_tools}  # ToolDef needed for is_async flag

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

        # Append the Message object directly — Ollama SDK accepts both dicts and Message
        # objects in the messages list and coerces each element independently. Appending
        # the raw Message avoids the Pydantic-objects-in-plain-dict serialization hazard.
        # If a future SDK version requires a uniform list type, switch to msg.model_dump().
        messages.append(msg)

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
            tool_def = tool_map_full.get(fn_name)
            if tool_def is None:
                tool_result = f"Error: unknown tool {fn_name!r}"
            else:
                try:
                    if tool_def.is_async:
                        # MCP proxy tools are async — await directly
                        tool_result = await tool_def.fn(**fn_args)
                    else:
                        # Built-in sync tools — run in thread to avoid blocking event loop
                        tool_result = await asyncio.to_thread(tool_def.fn, **fn_args)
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
            # Ollama tool response: no tool_call_id required (unlike OpenAI)
            messages.append({"role": "tool", "content": tool_result})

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
    except Exception as e:
        logger.debug("Failed to log run: %s", e, exc_info=True)  # must not crash the agent

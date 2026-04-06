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

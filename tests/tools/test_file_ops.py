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

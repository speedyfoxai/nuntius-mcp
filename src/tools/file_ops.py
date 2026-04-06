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
            except (IsADirectoryError, PermissionError, UnicodeDecodeError):
                continue
        return "\n".join(results) if results else "No matches"
    except Exception as e:
        return f"Error: {e}"

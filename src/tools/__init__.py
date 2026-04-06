# src/tools/__init__.py
import logging
from src.tools.registry import REGISTRY, get_enabled_tools

logger = logging.getLogger(__name__)

# Guard keeps the package importable even if an optional dependency is missing
for _mod in ["file_ops", "bash"]:
    try:
        __import__(f"src.tools.{_mod}")
    except ImportError as e:
        logger.warning("Tool module %s failed to import: %s", _mod, e)

__all__ = ["REGISTRY", "get_enabled_tools"]

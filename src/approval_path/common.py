from __future__ import annotations
from typing import Any


def value(obj: Any, *names: str, default=None):
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if obj is not None and hasattr(obj, name):
            return getattr(obj, name)
    return default


def truthy(obj: Any, *names: str) -> bool:
    return any(value(obj, name) is True for name in names)


def text_contains(obj: Any, words: tuple[str, ...]) -> bool:
    text = str(obj.model_dump() if hasattr(obj, "model_dump") else obj).casefold()
    return any(word in text for word in words)

"""Name-based model factory for non-Hydra entry points (e.g., the serving layer).

Hydra training scripts prefer `_target_` instantiation; this registry gives
the same mapping to callers that do not run under Hydra.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

_REGISTRY: dict[str, Callable[..., Any]] = {}


def register(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def _wrap(ctor: Callable[..., Any]) -> Callable[..., Any]:
        if name in _REGISTRY:
            raise KeyError(f"Model name already registered: {name}")
        _REGISTRY[name] = ctor
        return ctor

    return _wrap


def build(name: str, **cfg: Any) -> Any:
    if name not in _REGISTRY:
        raise KeyError(f"Unknown model: {name}. Registered: {sorted(_REGISTRY)}")
    return _REGISTRY[name](**cfg)

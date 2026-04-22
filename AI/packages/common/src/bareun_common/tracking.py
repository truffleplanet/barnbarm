"""Thin abstraction over the experiment tracker backend.

Default backend is Weights & Biases. Modules import this interface only —
no direct `import wandb` anywhere else. Tests use `NullTracker`; future
backend swaps (e.g., MLflow) need only a new implementation.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class ExperimentTracker(Protocol):
    def start_run(
        self,
        *,
        name: str,
        config: dict[str, Any],
        tags: list[str] | None = None,
    ) -> None: ...

    def log_params(self, params: dict[str, Any]) -> None: ...

    def log_metrics(self, metrics: dict[str, float], step: int | None = None) -> None: ...

    def log_artifact(
        self,
        path: str | Path,
        *,
        type: str,
        name: str | None = None,
    ) -> None: ...

    def finish(self) -> None: ...


class NullTracker:
    """No-op backend for unit tests and local dry runs."""

    def start_run(self, *, name, config, tags=None): ...
    def log_params(self, params): ...
    def log_metrics(self, metrics, step=None): ...
    def log_artifact(self, path, *, type, name=None): ...
    def finish(self): ...


def get_tracker(backend: str = "wandb") -> ExperimentTracker:
    """Factory — returns a tracker instance. W&B implementation deferred."""
    if backend == "null":
        return NullTracker()
    if backend == "wandb":
        # Lazy import so bareun_common itself does not require wandb at import time.
        raise NotImplementedError("WandbTracker not implemented yet")
    raise ValueError(f"Unknown tracker backend: {backend}")

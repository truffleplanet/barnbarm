"""Unified Hydra entry point for training any module.

Usage:
    uv run python scripts/train.py module=asr
    uv run python scripts/train.py module=asr +experiment=asr_smoke
    uv run python scripts/train.py -m module=asr preprocessing=peak,rms,none

Each module package is expected to expose `train_entrypoint(cfg: DictConfig)`;
this script dispatches by `cfg.module.name`.

V100 pin: CUDA_VISIBLE_DEVICES is forced to '3' here, before any torch
import in downstream modules. Override by exporting the env var before
launching.
"""

from __future__ import annotations

import os

# V100 idx 3 (per asr_experiment_plan memory). Must precede any torch import.
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "3")

import hydra
from omegaconf import DictConfig


@hydra.main(version_base=None, config_path="../configs", config_name="config")
def main(cfg: DictConfig) -> None:
    module_name = cfg.module.name if hasattr(cfg.module, "name") else cfg.module
    if module_name == "asr":
        from bareun_asr.train import train_entrypoint
        train_entrypoint(cfg)
        return
    raise NotImplementedError(
        f"Training entrypoint for module={module_name!r} not implemented yet."
    )


if __name__ == "__main__":
    main()

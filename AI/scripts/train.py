"""Unified Hydra entry point for training any module.

Usage:
    uv run python scripts/train.py module=asr model=wav2vec2_xlsr
    uv run python scripts/train.py -m model=wav2vec2_xlsr,wav2vec2_base   # sweep

Each module package should expose a `train_entrypoint(cfg: DictConfig) -> None`
function; this script dispatches by `cfg.module`.
"""

from __future__ import annotations

import hydra
from omegaconf import DictConfig, OmegaConf


@hydra.main(version_base=None, config_path="../configs", config_name="config")
def main(cfg: DictConfig) -> None:
    print(OmegaConf.to_yaml(cfg))
    module = cfg.get("module")
    raise NotImplementedError(
        f"Training entrypoint for module={module!r} not implemented yet."
    )


if __name__ == "__main__":
    main()

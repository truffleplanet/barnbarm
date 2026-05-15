"""Reproducibility helper."""

from __future__ import annotations

import os
import random

import numpy as np

from bareun_common.logging_util import get_logger

logger = get_logger(__name__)


def seed_everything(seed: int) -> None:
    """Seed python, numpy, and (if imported) torch for deterministic runs."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        # torch is optional for non-ML callers (e.g. schema-only consumers).
        # DEBUG-level breadcrumb instead of pass — operators who run with
        # BAREUN_LOG_LEVEL=DEBUG can see this path was taken.
        logger.debug(
            "seed_everything skipped torch — package unavailable",
            extra={"seed": seed},
        )

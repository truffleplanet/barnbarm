"""Phoneme-aware GOP threshold lookup.

Track-5 calibration deliverable.  Loads a per-phoneme threshold table
(produced by ``AI/scripts/calibrate_gop_thresholds.py``) and exposes a
lightweight callable for :func:`bareun_scoring.diagnose_utterance` to
consult instead of the flat 0.75 heuristic.

Design choices
--------------
* **Opt-in.**  Default behaviour is unchanged — callers pass a flat
  ``max_gop_ratio_suppress`` and nothing here runs.  To enable, either
  set ``BAREUN_GOP_PHONEME_AWARE=1`` in the environment, or pass
  ``phoneme_threshold_lookup=<PhonemeThresholdLookup>`` to
  ``diagnose_utterance``.
* **Frozen lookup, not a hot path.**  The JSON file is parsed once at
  import time of the lookup object; callers pass the instance into the
  scoring entry point.  ASR latency budget is not affected.
* **Backward-compatible fallback.**  When a phoneme is missing from the
  table (e.g. it was filtered out for thin native samples) the lookup
  returns the global heuristic default — the caller's behaviour matches
  what it did before calibration landed.

Schema
------
The JSON file at ``data/asr/phoneme_gop_thresholds.json`` looks like::

    {
        "_meta": {
            "generated_at": "2026-05-19",
            "percentile": 0.85,
            "min_n": 30,
            "default_threshold": 0.75,
            "source": "..."
        },
        "thresholds": {
            "uu": {
                "threshold": 0.66,
                "method": "native_substitute_percentile",
                "percentile": 0.85,
                "n_native_substitute": 97,
                "n_l2_substitute": 276,
                "n_used": 97
            },
            ...
        }
    }
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from bareun_common.logging_util import get_logger

logger = get_logger(__name__)


# Bundled lookup lives next to this module so wheels carry it.
_PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_LOOKUP_PATH = _PACKAGE_DIR / "data" / "phoneme_gop_thresholds.json"
ENV_LOOKUP_PATH = "BAREUN_GOP_PHONEME_THRESHOLDS"
ENV_ENABLE = "BAREUN_GOP_PHONEME_AWARE"


@dataclass(frozen=True)
class PhonemeThresholdLookup:
    """Frozen per-phoneme GOP threshold table.

    Attributes
    ----------
    default_threshold:
        Returned when the phoneme is not in ``thresholds`` (or when an
        ``unknown`` phoneme is queried). Should match the project-wide
        heuristic ``DEFAULT_MAX_GOP_RATIO_SUPPRESS``.
    thresholds:
        ``{phoneme → ratio}`` — the ratio above which a substitution
        diagnosis is suppressed (and may be reclassified as DISTORTION
        downstream).
    meta:
        The ``_meta`` block from the source JSON, kept around for
        provenance/debugging logs.
    """

    default_threshold: float = 0.75
    thresholds: dict[str, float] = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    def get(self, phoneme: str | None) -> float:
        """Return the threshold for ``phoneme``, or the default.

        Accepts ``None`` so callers don't need to special-case insertion
        ops (no canonical phoneme); we just return the default.
        """
        if phoneme is None:
            return self.default_threshold
        return self.thresholds.get(phoneme, self.default_threshold)

    def __contains__(self, phoneme: str) -> bool:
        return phoneme in self.thresholds

    def __len__(self) -> int:
        return len(self.thresholds)


def load_phoneme_threshold_lookup(
    path: Path | None = None,
    *,
    default_threshold: float = 0.75,
) -> PhonemeThresholdLookup:
    """Build a :class:`PhonemeThresholdLookup` from JSON on disk.

    Parameters
    ----------
    path:
        File location. Overridable order of precedence:

        1. Explicit ``path`` argument.
        2. ``BAREUN_GOP_PHONEME_THRESHOLDS`` environment variable.
        3. ``packages/scoring/data/phoneme_gop_thresholds.json`` (bundled).
    default_threshold:
        Returned for phonemes missing from the table.

    The function is intentionally forgiving — when the file is missing
    or malformed it logs a warning and returns an *empty* lookup whose
    ``get()`` always returns ``default_threshold``.  This means turning
    on the feature can never crash a production diagnose call.
    """
    candidate = path
    if candidate is None:
        env_path = os.environ.get(ENV_LOOKUP_PATH)
        if env_path:
            candidate = Path(env_path)
    if candidate is None:
        candidate = DEFAULT_LOOKUP_PATH

    if not candidate.exists():
        logger.warning(
            "phoneme_threshold_lookup file missing — falling back to flat default",
            extra={"path": str(candidate)},
        )
        return PhonemeThresholdLookup(default_threshold=default_threshold)

    try:
        payload = json.loads(candidate.read_text())
    except Exception as e:
        logger.warning(
            "phoneme_threshold_lookup parse failed — falling back to flat default",
            extra={"path": str(candidate), "error": f"{type(e).__name__}: {e}"},
        )
        return PhonemeThresholdLookup(default_threshold=default_threshold)

    meta = payload.get("_meta", {}) if isinstance(payload, dict) else {}
    raw = payload.get("thresholds", {}) if isinstance(payload, dict) else {}
    thresholds: dict[str, float] = {}
    for ph, entry in raw.items():
        if isinstance(entry, dict) and "threshold" in entry:
            try:
                thresholds[ph] = float(entry["threshold"])
            except (TypeError, ValueError):
                continue
        else:
            # Tolerate compact form {"uu": 0.66}.
            try:
                thresholds[ph] = float(entry)
            except (TypeError, ValueError):
                continue

    # If the file ships its own default, honor it.
    file_default = meta.get("default_threshold")
    if isinstance(file_default, (int, float)):
        default_threshold = float(file_default)

    logger.info(
        "loaded phoneme threshold lookup",
        extra={
            "path": str(candidate),
            "n_phonemes": len(thresholds),
            "default": default_threshold,
        },
    )

    return PhonemeThresholdLookup(
        default_threshold=default_threshold,
        thresholds=thresholds,
        meta=meta,
    )


def phoneme_aware_enabled() -> bool:
    """Returns True when ``BAREUN_GOP_PHONEME_AWARE`` is truthy."""
    return os.environ.get(ENV_ENABLE, "").lower() in ("1", "true", "yes", "on")


__all__ = [
    "DEFAULT_LOOKUP_PATH",
    "ENV_ENABLE",
    "ENV_LOOKUP_PATH",
    "PhonemeThresholdLookup",
    "load_phoneme_threshold_lookup",
    "phoneme_aware_enabled",
]

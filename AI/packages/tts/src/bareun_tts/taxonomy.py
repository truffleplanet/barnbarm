"""Machine-readable mirror of docs/models/tts-pronunciation-taxonomy.md.

Any change here requires the same change in the taxonomy doc; the two are
hand-synchronized (the doc is the prose source of truth, this module is the
validator-facing constant set).
"""

from __future__ import annotations

from typing import Final

TAXONOMY_VERSION: Final[str] = "v0"

STANDARD_RULE_IDS: Final[frozenset[str]] = frozenset(
    {
        "표준-제5항-다만",
        "표준-제9항",
        "표준-제10항",
        "표준-제11항",
        "표준-제12항-1",
        "표준-제12항-4",
        "표준-제13항",
        "표준-제14항",
        "표준-제17항",
        "표준-제18항",
        "표준-제19항",
        "표준-제20항",
        "표준-제23항",
        "표준-제24항",
        "표준-제25항",
        "표준-제26항",
        "표준-제27항",
        "표준-제28항",
        "표준-제29항",
        "표준-제30항",
    }
)

OOV_CATEGORIES: Final[frozenset[str]] = frozenset(
    {
        "oov-외래어",
        "oov-고유명사",
        "oov-신조어",
        "oov-숫자기호",
        "oov-영문약어",
        "oov-동음이의어",
        "oov-띄어쓰기",
    }
)

PRIORITIES: Final[tuple[str, ...]] = ("P0", "P1", "P2")

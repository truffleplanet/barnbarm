"""Jamo <-> integer ID vocabulary shared by G2P, ASR, and Scoring.

Vocabulary is versioned so an ASR checkpoint cannot be silently mixed with a
canonical sequence built from a different vocab.
"""

from __future__ import annotations

VOCAB_VERSION = "v0"

JAMO_SET: tuple[str, ...] = ()
JAMO_TO_ID: dict[str, int] = {}
ID_TO_JAMO: dict[int, str] = {}

CTC_BLANK_ID: int = 0
UNK_ID: int = 1

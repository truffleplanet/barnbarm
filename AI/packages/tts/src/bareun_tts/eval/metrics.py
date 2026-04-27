"""Edit-distance-based metrics for TTS evaluation.

CER: character-level distance between reference and hypothesis, normalized
by reference length. PER: same computation but on jamo decomposition of both
sides (using the compatibility-jamo grouping from `g2p_frontend`).

Implemented inline (no `jiwer` runtime dep) so these metrics stay available
in test/lint environments without the `eval` extras installed.
"""

from __future__ import annotations

from bareun_tts.g2p_frontend import pronunciation_to_jamo


def edit_distance(a: str, b: str) -> int:
    """Standard Levenshtein distance on arbitrary character sequences.

    Uses the rolling-row optimization (O(min(len(a), len(b))) space).
    """
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            sub = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert, delete, sub))
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    """Character Error Rate against `reference`.

    Whitespace in both strings is ignored (matches ASR convention — Whisper
    may or may not insert spaces). Returns 0.0 if both strings are empty.
    """
    ref = reference.replace(" ", "")
    hyp = hypothesis.replace(" ", "")
    if not ref and not hyp:
        return 0.0
    if not ref:
        return 1.0
    return edit_distance(ref, hyp) / len(ref)


def per_jamo(reference: str, hypothesis: str) -> float:
    """Phoneme-level (jamo-unit) error rate.

    Both sides are first decomposed via `pronunciation_to_jamo`, flattened
    (spaces removed), then Levenshtein-compared. Useful when 연음/자음군
    단순화 boundaries drift slightly but phonemes are mostly right.
    """
    ref = pronunciation_to_jamo(reference).replace(" ", "")
    hyp = pronunciation_to_jamo(hypothesis).replace(" ", "")
    if not ref and not hyp:
        return 0.0
    if not ref:
        return 1.0
    return edit_distance(ref, hyp) / len(ref)

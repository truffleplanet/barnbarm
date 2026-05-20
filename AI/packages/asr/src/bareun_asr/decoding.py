"""CTC decode helpers — slim, dependency-free (no jiwer, no torch).

Importable from inference contexts (BE/ai-service) without dragging in
the training-only stack (jiwer / Hydra / datasets / accelerate). The
heavier ``bareun_asr.metrics`` module wraps these for training-time
PER evaluation.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

# Tokens that are not real phonemes; filtered by string-rendering helpers.
SPECIAL_TOKENS: frozenset[str] = frozenset({"<pad>", "<unk>", "|"})


def ctc_greedy_decode(
    pred_ids: Any | Sequence[Sequence[int]], blank_id: int
) -> list[list[int]]:
    """Standard CTC collapse: drop consecutive repeats then drop blanks.

    Treats negative IDs (e.g. HF Trainer's -100 cross-batch padding) as blank.
    """
    decoded: list[list[int]] = []
    for seq in pred_ids:
        out: list[int] = []
        prev = -1
        for tok in seq:
            t = int(tok)
            if t < 0:
                t = blank_id
            if t != prev and t != blank_id:
                out.append(t)
            prev = t
        decoded.append(out)
    return decoded


def ctc_greedy_decode_with_frames(
    pred_ids: Any | Sequence[Sequence[int]], blank_id: int
) -> list[tuple[list[int], list[int]]]:
    """Same collapse as :func:`ctc_greedy_decode` but also reports the
    frame index at which each surviving token was first emitted.

    Returns one ``(token_ids, frame_indices)`` pair per sequence. Frame
    indices reference positions in the *input* (T, V) logit matrix and
    can be converted to seconds with the model's frame stride
    (``input_stride_sec`` in :class:`bareun_asr.PhonemeRecognizer`).
    """
    out: list[tuple[list[int], list[int]]] = []
    for seq in pred_ids:
        ids: list[int] = []
        frames: list[int] = []
        prev = -1
        for t, tok in enumerate(seq):
            tok_i = int(tok)
            if tok_i < 0:
                tok_i = blank_id
            if tok_i != prev and tok_i != blank_id:
                ids.append(tok_i)
                frames.append(t)
            prev = tok_i
        out.append((ids, frames))
    return out


def greedy_argmax_with_onset_blank_penalty(
    logits: Any,
    blank_id: int,
    *,
    penalty: float = 0.0,
    onset_window: int = 8,
) -> Any:
    """Per-frame argmax over ``logits`` after a *leading-onset* blank penalty.

    Standard greedy CTC takes ``argmax`` over each frame. When a learner
    produces a short, low-VOT onset stop (Korean ㄱ/ㅋ/ㄲ etc.) the consonant's
    posterior can be a close runner-up to the CTC blank token; blank then wins
    the argmax and the collapse step erases the consonant entirely — the
    "가카"→"아카" leading-onset deletion. Subtracting a small ``penalty`` from
    the blank logit lets such a runner-up phoneme win.

    Empirically (``scripts/sweep_blank_penalty.py``) a *global* blank penalty
    over-emits everywhere and inflates insertions / PER. Restricting the
    penalty to the **utterance-initial region** — every frame up to the first
    non-blank argmax emission plus ``onset_window`` frames — recovers leading
    onsets at ~10x lower insertion cost than the global variant, because the
    bulk of spurious insertions a global penalty creates land mid- and
    end-utterance, not at the very start.

    ``penalty=0.0`` (default) reproduces vanilla greedy argmax bit-for-bit
    (the early-return path), so callers that don't opt in are unaffected.

    Returns a 1-D array of per-frame argmax token ids (shape ``(T,)``),
    suitable for :func:`ctc_greedy_decode` / :func:`ctc_greedy_decode_with_frames`.
    """
    import numpy as np

    arr = np.asarray(logits)
    if arr.ndim != 2:
        raise ValueError(f"expected (T, V) logits, got shape {arr.shape}")
    if penalty == 0.0:
        return arr.argmax(axis=-1)

    base_pred = arr.argmax(axis=-1)
    # First frame whose argmax is a real (non-blank) emission. Everything up
    # to here + onset_window is the leading-onset region we penalize.
    first_emit = int(arr.shape[0])
    for t in range(arr.shape[0]):
        if int(base_pred[t]) != blank_id:
            first_emit = t
            break
    hi = min(int(arr.shape[0]), first_emit + max(0, int(onset_window)))
    if hi <= 0:
        return base_pred
    penalized = arr.copy()
    penalized[:hi, blank_id] -= penalty
    return penalized.argmax(axis=-1)


def ids_to_phoneme_str(
    ids: Iterable[int],
    id2tok: dict[int, str],
    skip: frozenset[str] = SPECIAL_TOKENS,
) -> str:
    """Space-joined phoneme tokens, special tokens dropped."""
    return " ".join(id2tok[int(i)] for i in ids if id2tok[int(i)] not in skip)


def emission_posteriors(
    logits: Any, token_ids: Sequence[int], frames: Sequence[int]
) -> list[float]:
    """Per-emission softmax probability of the argmax token at its frame.

    For each ``(token_id, frame)`` pair, computes
    ``softmax(logits[frame])[token_id]`` — the model's confidence in
    that emission. Used downstream to gate diagnoses: a low posterior
    means the ASR itself was uncertain, so any phoneme-level error
    we'd diagnose against this output is suspect.

    ``logits`` is expected to be a 2-D numpy array ``(T, V)``; we use
    a numerically-stable softmax (subtract per-frame max) to avoid
    overflow on large vocab logits without dragging in scipy.
    """
    import numpy as np

    arr = np.asarray(logits)
    if arr.ndim != 2:
        raise ValueError(f"expected (T, V) logits, got shape {arr.shape}")

    out: list[float] = []
    for tok, frame in zip(token_ids, frames, strict=True):
        row = arr[frame]
        m = row.max()
        e = np.exp(row - m)
        post = float(e[int(tok)] / e.sum())
        out.append(post)
    return out

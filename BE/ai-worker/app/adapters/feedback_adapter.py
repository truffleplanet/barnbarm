"""Project utterance-level FeedbackResult onto word-level wordResults.

Single hop between two contracts:

* upstream — :class:`bareun_common.schemas.FeedbackResult` (utterance-level
  messages + highlights + drills) and the list of
  :class:`bareun_scoring.diagnosis.DiagnosedError` that produced it.
* downstream — :class:`app.core.models.SpeechResponse.wordResults`, the
  word-keyed shape pinned in [AI/docs/be-ai-contract.md].

Algorithm:

1. Tokenize ``input_text`` by whitespace; for each Hangul char, record
   which word index it belongs to.
2. For each DiagnosedError, map ``canonical_syllable_index`` → Hangul
   char index → word index. Bucket errors per word.
3. Pair each error with the FeedbackMessage that was rendered for it
   (build_feedback preserves order, so we can zip).
4. For each word, emit one :class:`WordPronunciationResult` with
   ``feedback=[{type, content}]`` per bucketed error.

When ``skipped_reason`` is non-None (utterance guard tripped — length
deviation, error rate too high, etc.) we don't have reliable phoneme
diagnoses, so every word goes out as ``isCorrect=False`` with the
"읽기 오류" type and a single utterance-level note. This matches the
contract's reading_performance handling.
"""

from __future__ import annotations

import logging

from bareun_common.schemas import FeedbackResult, G2PResult
from bareun_scoring.diagnosis import DiagnosedError

from app.adapters.labels import (
    READING_PERF_DEFAULT_CONTENT,
    READING_PERF_LABEL,
    resolve_type_label,
)
from app.core.models import SpeechResponse, WordFeedback, WordPronunciationResult

logger = logging.getLogger(__name__)


_HANGUL_LO = 0xAC00
_HANGUL_HI = 0xD7A3


def _build_syllable_to_word(input_text: str) -> tuple[list[str], dict[int, int]]:
    """Return (word_tokens, syllable_idx → word_idx).

    Word tokens are split by whitespace; only Hangul syllables get a
    syllable index (matches how bareun_feedback indexes errors).
    """
    word_tokens = input_text.split()
    if not word_tokens:
        return [], {}
    syl_to_word: dict[int, int] = {}
    syl_idx = 0
    word_idx = 0
    # Walk char-by-char; advance word_idx on whitespace; map only Hangul.
    seen_text_in_word = False
    for ch in input_text:
        if ch.isspace():
            if seen_text_in_word:
                word_idx += 1
                seen_text_in_word = False
            continue
        if _HANGUL_LO <= ord(ch) <= _HANGUL_HI:
            syl_to_word[syl_idx] = word_idx
            syl_idx += 1
        seen_text_in_word = True
    return word_tokens, syl_to_word


def _pronunciation_per_word(g2p: G2PResult, n_words: int) -> list[str]:
    """Split g2p.pronunciation into ``n_words`` tokens with whitespace.

    g2pk2 preserves whitespace, so a simple ``split()`` aligns 1:1 with
    ``input_text.split()`` in practice. If it doesn't (degenerate case),
    we fall back to repeating the whole pronunciation so the response is
    still well-formed.
    """
    tokens = g2p.pronunciation.split()
    if len(tokens) == n_words:
        return tokens
    logger.warning(
        "pronunciation tokenization mismatch (text=%d words, pronunciation=%d) — "
        "falling back to whole-string standardPronunciation",
        n_words,
        len(tokens),
    )
    return [g2p.pronunciation] * n_words


def _should_surface(err: DiagnosedError, policy: str) -> bool:
    """Mirror of ``bareun_feedback.builder._should_surface``.

    Replicated here (rather than imported) so the adapter stays usable
    even if the builder reorganizes internals. The two must agree on
    which errors produce messages, otherwise we can't pair errors with
    messages by position.
    """
    if policy == "all":
        return True
    if err.tags.l1_signature is not None:
        return True
    if policy == "l1_plus_process" and err.tags.phonological_process is not None:
        return True
    return False


def to_word_results(
    *,
    input_text: str,
    g2p: G2PResult,
    diagnosed: list[DiagnosedError],
    feedback: FeedbackResult,
    surface_policy: str = "l1_only",
    skipped_reason: str | None = None,
) -> list[WordPronunciationResult]:
    """Build wordResults for one utterance. See module docstring for the
    contract this implements."""
    word_tokens, syl_to_word = _build_syllable_to_word(input_text)
    if not word_tokens:
        return []

    standard_per_word = _pronunciation_per_word(g2p, len(word_tokens))

    # ---- reading-performance / utterance guard fallback ----
    if skipped_reason:
        return [
            WordPronunciationResult(
                original=tok,
                standardPronunciation=std,
                userPronunciation="(불명확)",
                isCorrect=False,
                feedback=[
                    WordFeedback(
                        type=READING_PERF_LABEL,
                        content=READING_PERF_DEFAULT_CONTENT,
                    )
                ]
                if i == 0
                else [],  # one notice per utterance — attach to first word
            )
            for i, (tok, std) in enumerate(zip(word_tokens, standard_per_word))
        ]

    # ---- pair surfaced errors with messages by position ----
    # build_feedback walks `errors` in order and emits one message per
    # surfaced error that has a template. Replicating its surface filter
    # gives us the same sequence; zipping with feedback.messages then
    # pairs them. If templates miss for some surfaced errors the lengths
    # diverge — zip's shorter-list behavior drops the trailing untemplated
    # ones, which is the same thing builder.py does.
    surfaced = [err for err in diagnosed if _should_surface(err, surface_policy)]
    pairs = list(zip(surfaced, feedback.messages))

    # ---- bucket pairs per word ----
    errors_per_word: list[list[tuple[DiagnosedError, object]]] = [
        [] for _ in word_tokens
    ]
    for err, msg in pairs:
        syl = err.canonical_syllable_index
        if syl is None:
            continue
        word_idx = syl_to_word.get(syl)
        if word_idx is None or word_idx >= len(word_tokens):
            continue
        errors_per_word[word_idx].append((err, msg))

    results: list[WordPronunciationResult] = []
    for i, (tok, std) in enumerate(zip(word_tokens, standard_per_word)):
        feedback_items = [
            WordFeedback(type=resolve_type_label(err.tags), content=msg.text)
            for err, msg in errors_per_word[i]
        ]
        is_correct = len(feedback_items) == 0
        results.append(
            WordPronunciationResult(
                original=tok,
                standardPronunciation=std,
                userPronunciation=tok if is_correct else std,
                isCorrect=is_correct,
                feedback=feedback_items,
            )
        )
    return results


__all__ = ["to_word_results", "SpeechResponse"]

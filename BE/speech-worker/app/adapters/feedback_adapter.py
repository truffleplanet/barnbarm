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

WS1 changes (P0 user-visible):

* ``userPronunciation`` is *never* the "(불명확)" sentinel anymore. When
  the utterance guard tripped (``skipped_reason`` is non-None) the cause
  is carried via the per-word ``notice`` field (one notice attached to the
  first word). ``userPronunciation`` is sliced from ``recognized_text``
  when available, otherwise an empty string — but never a placeholder
  label.
* The default ``userPronunciation`` for normal (non-skipped) utterances
  is also sliced from ``recognized_text`` instead of falling back to
  ``tok`` or ``std``. That fallback misled the user about what they had
  said; the user must see their own (한글-reconstructed) pronunciation.
* Each word's ``phonemeResults`` is populated from the bucketed
  ``DiagnosedError`` records so FE can render jamo-level mismatch detail.
"""

from __future__ import annotations

import logging

from bareun_common.schemas import FeedbackResult, G2PResult
from bareun_scoring.diagnosis import DiagnosedError

from app.adapters.labels import (
    READING_PERF_DEFAULT_CONTENT,
    resolve_type_label,
)
from app.core.models import (
    PhonemeResult,
    ReadingPerformanceNotice,
    SpeechResponse,
    WordFeedback,
    WordPronunciationResult,
)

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


def _word_syllable_offsets(input_text: str) -> list[int]:
    """For each whitespace-split word, the 0-based syllable index at which
    the word begins. Used to map a word's local jamo position back to a
    global syllable index when building ``phonemeResults``.
    """
    offsets: list[int] = []
    syl_idx = 0
    seen_text_in_word = False
    pending_offset: int | None = None
    for ch in input_text:
        if ch.isspace():
            if seen_text_in_word:
                seen_text_in_word = False
                pending_offset = None
            continue
        if not seen_text_in_word:
            offsets.append(syl_idx)
            seen_text_in_word = True
        if _HANGUL_LO <= ord(ch) <= _HANGUL_HI:
            syl_idx += 1
        _ = pending_offset  # silence unused-loop-var
    return offsets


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


def _recognized_per_word(recognized_text: str, n_words: int) -> list[str]:
    """Slice ``recognized_text`` into ``n_words`` Hangul word tokens.

    WS2 populates ``recognized_text`` as a whitespace-preserving Hangul
    reconstruction of the K-SAMPA phoneme tokens. With high-fidelity
    reconstruction the whitespace pattern mirrors ``input_text.split()``.

    Length-mismatch policy (WS1 guarantee — see Critical Files in the
    plan): we never invent text the recognizer didn't produce. Specifically:

    * Token count matches → 1:1 zip, returned as-is.
    * Token count mismatch and ``recognized_text`` non-empty → put the
      entire reconstructed string on word 0 and emit empty strings for
      the rest. This way the user still sees what they said somewhere,
      and the empty strings are unambiguously "we couldn't attribute
      this slice to a specific word".
    * ``recognized_text`` empty (e.g. WS2 not yet wired) → all empty
      strings. Caller (the adapter) keeps userPronunciation = "" so
      "(불명확)" never appears.
    """
    if n_words <= 0:
        return []
    if not recognized_text:
        return [""] * n_words
    tokens = recognized_text.split()
    if len(tokens) == n_words:
        return tokens
    # Mismatch: degrade to "everything on word 0" rather than dropping
    # any of the user's reconstructed pronunciation. Log so WS2 round-trip
    # regressions are visible.
    logger.warning(
        "recognized_text tokenization mismatch (text=%d words, recognized=%d); "
        "attributing whole reconstruction to word 0",
        n_words,
        len(tokens),
    )
    out = [""] * n_words
    out[0] = recognized_text.strip()
    return out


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


def _build_phoneme_results(
    errors_in_word: list[DiagnosedError],
    word_syllable_offset: int,
) -> list[PhonemeResult] | None:
    """Convert per-word DiagnosedError list to FE-facing PhonemeResult list.

    Returns ``None`` when there are no diagnosed errors for the word —
    this keeps the wire payload identical to the legacy shape for words
    we have nothing to say about (FE branches on null).

    ``word_syllable_offset`` is the syllable index at which this word
    starts; subtracting it from the error's global ``canonical_syllable_index``
    yields the word-local syllable index FE uses for highlight grouping.
    """
    if not errors_in_word:
        return None

    out: list[PhonemeResult] = []
    for err in errors_in_word:
        canonical = err.op.canon if err.op.canon is not None else ""
        realized = err.op.realized  # None for omissions
        # Errors with no canonical anchor (pure insertions) still get a row
        # so FE can render the spurious phoneme; canonical falls back to ""
        # so the schema (which requires a non-null string) stays valid.
        syl_global = err.canonical_syllable_index
        syl_local = (
            (syl_global - word_syllable_offset)
            if syl_global is not None
            else 0
        )
        if syl_local < 0:
            syl_local = 0
        form = err.tags.error_form.value if err.tags.error_form is not None else None
        l1sig = (
            err.tags.l1_signature.value
            if err.tags.l1_signature is not None
            else None
        )
        out.append(
            PhonemeResult(
                canonical=canonical,
                realized=realized,
                isCorrect=False,
                syllableIndex=syl_local,
                errorForm=form,
                l1Signature=l1sig,
            )
        )
    return out


def to_word_results(
    *,
    input_text: str,
    g2p: G2PResult,
    diagnosed: list[DiagnosedError],
    feedback: FeedbackResult,
    surface_policy: str = "l1_plus_process",
    skipped_reason: str | None = None,
    recognized_text: str = "",
) -> list[WordPronunciationResult]:
    """Build wordResults for one utterance. See module docstring for the
    contract this implements.

    ``recognized_text`` is the K-SAMPA → 한글 reconstruction of what the
    learner actually said (populated by WS2; empty string when WS2 hasn't
    wired the pipeline yet). It is sliced per-word and stored as each
    word's ``userPronunciation`` — the previous "(불명확)"/tok-or-std
    fallback is gone.
    """
    word_tokens, syl_to_word = _build_syllable_to_word(input_text)
    if not word_tokens:
        return []

    standard_per_word = _pronunciation_per_word(g2p, len(word_tokens))
    recognized_per_word = _recognized_per_word(recognized_text, len(word_tokens))

    # ---- reading-performance / utterance guard fallback ----
    if skipped_reason:
        # Reason key is normalized so FE can branch deterministically.
        # WS1 only emits "reading_performance"; later versions may add
        # "audio_off_script" etc. — see ReadingPerformanceNotice docstring.
        notice = ReadingPerformanceNotice(
            type="reading_performance",
            message=READING_PERF_DEFAULT_CONTENT,
        )
        results: list[WordPronunciationResult] = []
        for i, (tok, std, user) in enumerate(
            zip(word_tokens, standard_per_word, recognized_per_word)
        ):
            results.append(
                WordPronunciationResult(
                    original=tok,
                    standardPronunciation=std,
                    # NEVER "(불명확)" — empty string when no reconstruction.
                    userPronunciation=user,
                    isCorrect=False,
                    feedback=[],  # no per-phoneme feedback; cause is in `notice`
                    phonemeResults=None,
                    notice=notice if i == 0 else None,
                )
            )
        return results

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

    # Bucket *all* DiagnosedErrors per word for phonemeResults — including
    # errors that weren't surfaced under the current policy. FE renders
    # per-phoneme mismatch independently of whether a feedback message
    # fired (jamo-highlight is informational, not the prescriptive feedback).
    errors_for_phoneme: list[list[DiagnosedError]] = [[] for _ in word_tokens]
    for err in diagnosed:
        syl = err.canonical_syllable_index
        if syl is None:
            continue
        word_idx = syl_to_word.get(syl)
        if word_idx is None or word_idx >= len(word_tokens):
            continue
        errors_for_phoneme[word_idx].append(err)

    syllable_offsets = _word_syllable_offsets(input_text)

    results = []
    for i, (tok, std, user) in enumerate(
        zip(word_tokens, standard_per_word, recognized_per_word)
    ):
        feedback_items = [
            WordFeedback(type=resolve_type_label(err.tags), content=msg.text)
            for err, msg in errors_per_word[i]
        ]
        is_correct = len(feedback_items) == 0
        word_offset = (
            syllable_offsets[i] if i < len(syllable_offsets) else 0
        )
        phoneme_results = _build_phoneme_results(
            errors_for_phoneme[i], word_offset
        )
        results.append(
            WordPronunciationResult(
                original=tok,
                standardPronunciation=std,
                # WS1: always recognized_text slice, never tok/std fallback.
                # Empty string when WS2 hasn't reconstructed it yet — the
                # user sees a blank rather than mis-attributed text.
                userPronunciation=user,
                isCorrect=is_correct,
                feedback=feedback_items,
                phonemeResults=phoneme_results,
            )
        )
    return results


__all__ = ["to_word_results", "SpeechResponse"]

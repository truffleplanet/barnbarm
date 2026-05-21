"""Project utterance-level FeedbackResult onto word-level wordResults.

Single hop between two contracts:

* upstream — :class:`bareun_common.schemas.FeedbackResult` (utterance-level
  messages + highlights + drills) and the list of
  :class:`bareun_scoring.diagnosis.DiagnosedError` that produced it.
* downstream — :class:`app.core.models.SpeechResponse.wordResults`, the
  word-keyed shape pinned in [AI/docs/contracts/be-ai-contract.md].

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
import os

from bareun_common.schemas import FeedbackResult, G2PResult
from bareun_g2p import ksampa_to_jamo
from bareun_scoring.alignment import AlignOp
from bareun_scoring.diagnosis import DiagnosedError

from app.adapters.labels import (
    AUDIO_OFF_SCRIPT_CONTENT,
    FALSE_POSITIVE_PHONEME_MISMATCH_FLOOR,
    OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD,
    OFF_SCRIPT_LENGTH_RATIO_MIN,
    OFF_SCRIPT_PHONEME_MISMATCH_THRESHOLD,
    READING_PERF_DEFAULT_CONTENT,
    resolve_type_label,
)
from app.core.models import (
    DrillPairResponse,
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


def _canonical_phoneme_to_word(pronunciation: str) -> list[int]:
    """For each canonical K-SAMPA phoneme index, the word it belongs to.

    The phoneme axis mirrors ``hangul_to_ksampa(pronunciation)``: every
    Hangul syllable contributes its onset (unless silent ㅇ), nucleus and
    optional coda, in NFD order. Whitespace in ``pronunciation`` marks a
    word boundary but emits no phoneme, so it only advances ``word_idx``.

    Returned list aligns 1:1 with ``hangul_to_ksampa(pronunciation)`` and is
    indexed by ``AlignOp.canon_idx``. ``g2pk2`` preserves whitespace and
    Korean phonological rules never change syllable count or word
    boundaries, so this word axis matches ``input_text.split()`` 1:1
    (verified in tests).
    """
    import unicodedata

    nfd = unicodedata.normalize("NFD", pronunciation)
    out: list[int] = []
    word_idx = 0
    seen_text_in_word = False
    for ch in nfd:
        cp = ord(ch)
        if ch.isspace():
            if seen_text_in_word:
                word_idx += 1
                seen_text_in_word = False
            continue
        if 0x1100 <= cp <= 0x1112:
            seen_text_in_word = True
            if ch != "ᄋ":  # silent onset ㅇ emits no phoneme
                out.append(word_idx)
        elif 0x1161 <= cp <= 0x1175 or 0x11A8 <= cp <= 0x11C2:
            seen_text_in_word = True
            out.append(word_idx)
        else:
            # Latin / punctuation inside a word — no phoneme, but keep the
            # word "open" so a following syllable stays in the same word.
            seen_text_in_word = True
    return out


def _coerce_alignment(alignment: object) -> list[AlignOp]:
    """Return ``alignment`` as a clean ``list[AlignOp]``.

    Defensive: callers may pass ``None`` (legacy), or — in unit tests that
    mock ``diagnose_utterance`` — a ``MagicMock`` whose ``.alignment`` is not a
    real list. We keep only genuine :class:`AlignOp` items so the phoneme
    helpers never iterate or ``len()`` a mock (which silently yields nonsense
    and once caused a ZeroDivisionError). In production this is a no-op: the
    pipeline always hands us a real list.
    """
    if not isinstance(alignment, (list, tuple)):
        return []
    return [op for op in alignment if isinstance(op, AlignOp)]


def _word_phoneme_mismatch(
    alignment: list[AlignOp],
    pronunciation: str,
    n_words: int,
) -> list[bool]:
    """Per-word boolean: does any *mismatch* alignment op touch the word?

    Operates on the raw canonical↔realized phoneme alignment (jiwer
    Levenshtein) rather than on the K-SAMPA→한글 reconstruction. A word is
    flagged when a ``substitute`` or ``delete`` op anchors to one of its
    canonical phonemes, or an ``insert`` op (no canonical anchor) carries into
    it under the same carry-forward convention as the recognized-text
    projection.

    This is the phoneme-level signal behind ``isCorrect`` (Issue 2 fix). It
    deliberately ignores the Hangul reconstruction because ``ksampa_to_hangul``
    is lossy/ambiguous (e.g. nucleus ``ee``/``ye``/``we`` reconstruct to a
    different but valid syllable: 계세요 → 걔새요), so a char-level Hangul
    comparison flagged perfectly-pronounced words as wrong. Phonemes are the
    unit the diagnosis actually aligned, so comparing them is both correct and
    free of reconstruction noise.

    ``equal`` ops (and an empty alignment) leave every word ``False``.
    """
    result = [False] * n_words
    alignment = _coerce_alignment(alignment)
    if n_words <= 0 or not alignment or not pronunciation:
        return result
    phon_to_word = _canonical_phoneme_to_word(pronunciation)
    if not phon_to_word:
        return result
    n_phon = len(phon_to_word)
    last_word: int | None = None
    for op in alignment:
        if op.canon_idx is not None and 0 <= op.canon_idx < n_phon:
            w = phon_to_word[op.canon_idx]
            last_word = w if last_word is None else max(last_word, w)
            if op.op in ("substitute", "delete") and 0 <= w < n_words:
                result[w] = True
        elif op.op == "insert":
            # Inserted phoneme has no canonical anchor; attribute to the word
            # of the preceding anchor (carry-forward), else the first word.
            wi = last_word if last_word is not None else 0
            if 0 <= wi < n_words:
                result[wi] = True
    return result


def _phoneme_mismatch_rate(alignment: list[AlignOp]) -> float:
    """Fraction of alignment ops that are mismatches (substitute/delete/insert).

    Normalised by the number of *aligned canonical positions* (equal +
    substitute + delete) so a flurry of inserts can push the rate above 1.0
    only when realised material vastly exceeds canonical — exactly the
    "learner read something else entirely" signal the safety floor wants.

    Returns ``0.0`` for an empty alignment (nothing to judge).
    """
    alignment = _coerce_alignment(alignment)
    if not alignment:
        return 0.0
    mismatch = sum(
        1 for op in alignment if op.op in ("substitute", "delete", "insert")
    )
    canon_positions = sum(
        1 for op in alignment if op.op in ("equal", "substitute", "delete")
    )
    denom = canon_positions if canon_positions > 0 else len(alignment)
    if denom <= 0:
        return 0.0
    return mismatch / denom


def _recognized_per_word_from_alignment(
    *,
    alignment: list[AlignOp],
    pronunciation: str,
    n_words: int,
) -> list[str] | None:
    """Slice the realized (recognized) phonemes per word via phoneme alignment.

    The recognizer concatenates phonemes with no word delimiter (wav2vec2's
    ``|`` token is dropped during CTC decoding and g2pk2 strips whitespace
    when producing canonical K-SAMPA), so ``recognized_text`` arrives as one
    unbroken Hangul chunk. We therefore cannot split it on whitespace.

    Instead we reuse the canonical↔realized phoneme alignment that
    ``diagnose_utterance`` already computed (jiwer Levenshtein). Each
    realized phoneme is attributed to the word of the canonical phoneme it
    aligned to; the per-word phoneme groups are then re-synthesised to Hangul
    with ``ksampa_to_hangul`` — the same function that built
    ``recognized_text`` — so each word shows only the slice of the learner's
    pronunciation that lines up with it.

    Carry-forward semantics for phonemes with no canonical anchor (jiwer
    ``insert`` ops) and for the leading run before the first anchor — this is
    the part the AA implementation got wrong when the *first* word was dropped:

    * **Inserts after an anchor** carry forward to the word of the *previous*
      canonical anchor (``last_word``).
    * **A leading run with no prior anchor** (the utterance opens with inserts,
      or the recognizer's first phonemes precede the first surviving canonical
      match) looks *ahead* to the word of the next canonical anchor instead of
      defaulting to word 0. Defaulting to 0 was the bug: when the learner
      dropped the first word, leading material was wrongly piled onto it.
    * **The anchor word is forced monotonic non-decreasing.** jiwer alignment
      is monotonic in ``canon_idx``, so a *backward* word jump can only come
      from a coincidental phoneme match into an already-passed (dropped) word;
      clamping forward keeps a dropped word empty rather than letting a later
      word's phonemes leak back into it.

    Returns ``None`` when projection is not possible (no alignment, empty
    pronunciation, or no realized phonemes survive), letting the caller fall
    back to the whitespace/proportional path. Acoustic confidence and the
    phoneme diagnosis itself are untouched — this only governs *display*
    attribution of the reconstructed Hangul.

    Known limitation (carried over from the AA word-split fix): when a dropped
    word's canonical phonemes happen to *equal/substitute*-align onto a
    following word's realized phonemes (a coincidental segmental overlap, e.g.
    a dropped first word whose successor shares an onset), jiwer attributes
    those realized phonemes to the dropped word's canonical span and no
    projection rule can move them without re-aligning. See
    [AI/docs/archive/word-align-robust-2026-05-20.md] §한계.
    """
    alignment = _coerce_alignment(alignment)
    if n_words <= 0 or not alignment or not pronunciation:
        return None
    from bareun_g2p import ksampa_to_hangul

    phon_to_word = _canonical_phoneme_to_word(pronunciation)
    if not phon_to_word:
        return None
    n_phon = len(phon_to_word)

    # For each op, the word of the nearest canonical anchor at-or-after it.
    # Used so a leading insert run attaches to the first *real* word rather
    # than defaulting to word 0 (the dropped-first-word bug).
    next_anchor_word: list[int | None] = [None] * len(alignment)
    upcoming: int | None = None
    for i in range(len(alignment) - 1, -1, -1):
        op = alignment[i]
        if op.canon_idx is not None and 0 <= op.canon_idx < n_phon:
            upcoming = phon_to_word[op.canon_idx]
        next_anchor_word[i] = upcoming

    per_word_phonemes: list[list[str]] = [[] for _ in range(n_words)]
    last_word: int | None = None
    any_realized = False
    for i, op in enumerate(alignment):
        # Resolve and advance the anchor via this op's canonical phoneme.
        if op.canon_idx is not None and 0 <= op.canon_idx < n_phon:
            w = phon_to_word[op.canon_idx]
            # Monotonic clamp — never move the anchor backward into a word we
            # already passed (a backward jump is a coincidental match, not a
            # real return to an earlier word).
            last_word = w if last_word is None else max(last_word, w)
        # Deletions have no realized phoneme — they only advance the anchor.
        if op.realized is None:
            continue
        # Choose the word for this realized phoneme: previous anchor if we
        # have one, else look ahead to the next anchor, else word 0.
        if last_word is not None:
            word_idx = last_word
        elif next_anchor_word[i] is not None:
            word_idx = next_anchor_word[i]  # type: ignore[assignment]
        else:
            word_idx = 0
        if 0 <= word_idx < n_words:
            per_word_phonemes[word_idx].append(op.realized)
            any_realized = True
    if not any_realized:
        return None

    return [ksampa_to_hangul(toks) if toks else "" for toks in per_word_phonemes]


def _recognized_per_word_proportional(recognized_text: str, n_words: int) -> list[str]:
    """Distribute a single-chunk ``recognized_text`` across words by syllable count.

    Last-resort fallback when phoneme-alignment projection is unavailable
    (e.g. the diagnosis was skipped, so no alignment exists) yet the
    whitespace token count still mismatches ``n_words``. Splits the
    reconstructed Hangul into ``n_words`` contiguous slices proportional to
    each word's share of the total syllable budget.

    This never invents characters (WS1 guarantee) — it only re-buckets the
    syllables the recognizer actually produced. It is strictly better than
    the legacy "everything on word 0" behaviour, which mis-attributed the
    whole utterance to the first word.
    """
    chunk = recognized_text.strip()
    if n_words == 1:
        return [chunk]
    syllables = [c for c in chunk if _HANGUL_LO <= ord(c) <= _HANGUL_HI]
    n_syl = len(syllables)
    if n_syl == 0:
        # No Hangul syllables to distribute — keep the raw chunk on word 0.
        out = [""] * n_words
        out[0] = chunk
        return out
    # Even split with the remainder spread over the leading words so no
    # syllable is dropped and total length is preserved.
    base, extra = divmod(n_syl, n_words)
    out = []
    cursor = 0
    for i in range(n_words):
        take = base + (1 if i < extra else 0)
        out.append("".join(syllables[cursor : cursor + take]))
        cursor += take
    return out


def _recognized_per_word(
    recognized_text: str,
    n_words: int,
    *,
    alignment: list[AlignOp] | None = None,
    pronunciation: str | None = None,
) -> list[str]:
    """Slice ``recognized_text`` into ``n_words`` Hangul word tokens.

    ``recognized_text`` is the K-SAMPA → 한글 reconstruction of what the
    learner said. Because CTC decoding drops the word-delimiter token and
    g2pk2 strips whitespace from the canonical phonemes, the reconstruction
    arrives as one unbroken chunk with no reliable word boundaries — so a
    plain ``split()`` collapses to a single token and the whole utterance
    used to land on word 0 (the reported bug).

    Resolution order:

    1. Whitespace tokenization matches ``n_words`` 1:1 → return as-is (the
       rare case where boundaries survived, plus the hand-crafted test
       fixtures that pass already-spaced strings).
    2. Phoneme-alignment projection (``alignment`` + ``pronunciation``
       supplied) → attribute each realized phoneme to its aligned word and
       re-synthesise per word. This is the accurate path for the real
       pipeline; near-zero cost since the alignment already exists.
    3. Syllable-proportional split → contiguous slices sized by each word's
       syllable share. Last resort when no alignment is available.

    WS1 guarantee throughout: we never invent text the recognizer didn't
    produce, and ``recognized_text`` empty → all empty strings so the
    "(불명확)" sentinel never appears.
    """
    if n_words <= 0:
        return []
    if not recognized_text:
        return [""] * n_words
    tokens = recognized_text.split()
    if len(tokens) == n_words:
        return tokens

    # Token count mismatch — recognized_text is (almost always) one chunk
    # with no word boundaries. Try phoneme-alignment projection first.
    if alignment and pronunciation:
        projected = _recognized_per_word_from_alignment(
            alignment=alignment,
            pronunciation=pronunciation,
            n_words=n_words,
        )
        if projected is not None:
            return projected

    # No alignment available (e.g. skipped diagnosis) — degrade to a
    # syllable-proportional split rather than dumping everything on word 0.
    logger.warning(
        "recognized_text tokenization mismatch (text=%d words, recognized=%d) "
        "and no phoneme alignment available; distributing by syllable count",
        n_words,
        len(tokens),
    )
    return _recognized_per_word_proportional(recognized_text, n_words)


def _levenshtein_chars(a: str, b: str) -> int:
    """Character-level Levenshtein distance (whitespace already stripped by caller)."""
    if not a:
        return len(b)
    if not b:
        return len(a)
    m, n = len(a), len(b)
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1]
            else:
                cur[j] = 1 + min(prev[j - 1], prev[j], cur[j - 1])
        prev = cur
    return prev[n]


def _classify_skipped_notice(
    *,
    skipped_reason: str,
    recognized_text: str,
    input_text: str,
) -> ReadingPerformanceNotice:
    """Return the appropriate notice for a skipped utterance.

    Priority: ``audio_off_script`` fires first when the recognized text
    diverges significantly from ``input_text`` — the learner said something
    else, so the acoustic quality notice would be misleading.  Otherwise
    the default ``reading_performance`` notice is returned.

    Two independent off-script signals (either fires):
      1. Char edit rate > OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD (0.70)
      2. Recognized length ratio < OFF_SCRIPT_LENGTH_RATIO_MIN (0.50)

    When ``recognized_text`` is empty we cannot compute the ratio, so we
    fall back to ``reading_performance`` — the user may have been silent
    and we don't want to tell them they said the wrong thing.
    """
    if recognized_text:
        canonical_chars = "".join(input_text.split())
        realized_chars = "".join(recognized_text.split())
        n_canonical = len(canonical_chars)
        if n_canonical > 0:
            edits = _levenshtein_chars(canonical_chars, realized_chars)
            edit_rate = edits / n_canonical
            len_ratio = len(realized_chars) / n_canonical
            is_off_script = (
                edit_rate > OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD
                or len_ratio < OFF_SCRIPT_LENGTH_RATIO_MIN
            )
            if is_off_script:
                return ReadingPerformanceNotice(
                    type="audio_off_script",
                    message=AUDIO_OFF_SCRIPT_CONTENT,
                )

    return ReadingPerformanceNotice(
        type="reading_performance",
        message=READING_PERF_DEFAULT_CONTENT,
    )


def _detect_false_positive_mismatch(
    *,
    alignment: list[AlignOp] | None,
) -> ReadingPerformanceNotice | None:
    """Return a notice when the *phoneme* alignment shows a large mismatch
    even though the diagnoser surfaced no errors.

    Guards against the ASR (wav2vec2 + beam+LM) absorbing a large user
    mismatch into canonical and silently returning isCorrect=True for a
    blatantly wrong reading.  When every word in the non-skipped path is
    marked correct yet the raw canonical↔realized phoneme alignment is mostly
    mismatches, force a notice + isCorrect=False on word 0.

    Issue-2 fix (2026-05-20): the previous implementation diffed the
    ``ksampa_to_hangul`` reconstruction against ``input_text`` char-by-char.
    That char metric was fooled by reconstruction ambiguity (계세요→걔새요),
    flagging perfect pronunciations. The floor now reads the phoneme alignment
    — the same unit the diagnosis aligns — so reconstruction noise can never
    trip it.

    Returns:
      * ``audio_off_script`` when the phoneme mismatch rate exceeds the
        off-script threshold (default 0.70) — same wire type the FE uses for
        the "녹음 내용이 원문과 크게 달라요" red card.
      * ``reading_performance`` for the in-between range (floor..off-script) —
        milder amber card that still surfaces a "다시 녹음하기" CTA.
      * ``None`` when the mismatch is below the floor (happy path), or when
        there is no alignment to judge.

    Disabled when ``BAREUN_FP_FLOOR_ENABLED=0`` to recover legacy behavior.
    """
    if os.environ.get("BAREUN_FP_FLOOR_ENABLED", "1") == "0":
        return None
    if not alignment:
        # No phoneme alignment (e.g. skipped diagnosis) — utterance_guard /
        # the skipped-reason path owns that case.
        return None

    try:
        mismatch_floor = float(
            os.environ.get(
                "BAREUN_FP_PHONEME_MISMATCH_FLOOR",
                FALSE_POSITIVE_PHONEME_MISMATCH_FLOOR,
            )
        )
    except ValueError:
        # malformed env — fall back to default
        mismatch_floor = FALSE_POSITIVE_PHONEME_MISMATCH_FLOOR

    rate = _phoneme_mismatch_rate(alignment)
    if rate <= mismatch_floor:
        return None

    # Strong off-script signal → red card; otherwise milder amber card.
    if rate > OFF_SCRIPT_PHONEME_MISMATCH_THRESHOLD:
        return ReadingPerformanceNotice(
            type="audio_off_script",
            message=AUDIO_OFF_SCRIPT_CONTENT,
        )
    return ReadingPerformanceNotice(
        type="reading_performance",
        message=READING_PERF_DEFAULT_CONTENT,
    )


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
        canonical = ksampa_to_jamo(err.op.canon) if err.op.canon is not None else ""
        realized = ksampa_to_jamo(err.op.realized) if err.op.realized is not None else None  # None for omissions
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
                posterior=err.asr_posterior,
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
    alignment: list[AlignOp] | None = None,
) -> list[WordPronunciationResult]:
    """Build wordResults for one utterance. See module docstring for the
    contract this implements.

    ``recognized_text`` is the K-SAMPA → 한글 reconstruction of what the
    learner actually said (populated by WS2; empty string when WS2 hasn't
    wired the pipeline yet). It is sliced per-word and stored as each
    word's ``userPronunciation`` — the previous "(불명확)"/tok-or-std
    fallback is gone.

    ``alignment`` is the canonical↔realized phoneme alignment from
    ``UtteranceDiagnosis.alignment``. When supplied it drives per-word
    slicing of ``recognized_text`` via phoneme-alignment projection
    (``_recognized_per_word``), which is the only reliable way to split the
    delimiter-less reconstruction back into words. Optional so existing
    callers (and tests passing already-spaced strings) keep working.
    """
    word_tokens, syl_to_word = _build_syllable_to_word(input_text)
    if not word_tokens:
        return []

    standard_per_word = _pronunciation_per_word(g2p, len(word_tokens))
    recognized_per_word = _recognized_per_word(
        recognized_text,
        len(word_tokens),
        alignment=alignment,
        pronunciation=g2p.pronunciation,
    )

    # ---- reading-performance / utterance guard fallback ----
    if skipped_reason:
        # Classify notice type: audio_off_script when the recognized text
        # diverges significantly from input_text; reading_performance otherwise.
        # ``_classify_skipped_notice`` encapsulates the threshold logic so the
        # FE branch (speech-pronunciation-result-detail-dialog.tsx:99-109)
        # receives the correct type without any FE-side changes.
        notice = _classify_skipped_notice(
            skipped_reason=skipped_reason,
            recognized_text=recognized_text,
            input_text=input_text,
        )
        # H2 hotfix 2026-05-19 — production observed zero feedback messages
        # for skipped utterances because the notice lived in a separate field
        # FE did not always render. Surface the notice text as a generic
        # ``WordFeedback`` on the first word too so the message column is
        # never empty.
        guard_fb = WordFeedback(
            type="발음 재시도",
            content=notice.message,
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
                    feedback=[guard_fb] if i == 0 else [],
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

    # Issue-2 fix: a word is correct only when it has no surfaced feedback AND
    # the raw phoneme alignment shows no mismatch op in its span. This decides
    # ``isCorrect`` at the phoneme level — the unit the diagnosis aligned —
    # instead of comparing the lossy/ambiguous ``ksampa_to_hangul``
    # reconstruction against the canonical Hangul (which flagged perfect
    # pronunciations like 계세요→걔새요 as wrong). When no alignment is
    # available (skipped/legacy callers) the list is all-False, so the
    # decision degrades to the original feedback-only rule.
    word_mismatch = _word_phoneme_mismatch(
        alignment or [], g2p.pronunciation, len(word_tokens)
    )

    results = []
    for i, (tok, std, user) in enumerate(
        zip(word_tokens, standard_per_word, recognized_per_word)
    ):
        feedback_items = [
            WordFeedback(type=resolve_type_label(err.tags), content=msg.text)
            for err, msg in errors_per_word[i]
        ]
        has_phoneme_mismatch = word_mismatch[i] if i < len(word_mismatch) else False
        is_correct = len(feedback_items) == 0 and not has_phoneme_mismatch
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

    # Safety floor — ASR/LM may absorb a large mismatch and leave the
    # diagnoser with no surfaced feedback, so the learner gets words flipped
    # to isCorrect=False (by the per-word phoneme check above) but with no
    # explanation of *why*. When the utterance-level phoneme alignment is
    # mostly mismatches AND no per-word feedback fired, attach the off-script /
    # reading-performance notice + a "발음 재시도" message to word 0 so the FE
    # red/amber card has content. Phoneme-based (Issue-2 fix) so the
    # ksampa_to_hangul reconstruction ambiguity can never trip it.
    no_feedback_surfaced = all(not w.feedback for w in results)
    if results and no_feedback_surfaced:
        fp_notice = _detect_false_positive_mismatch(alignment=alignment)
        if fp_notice is not None:
            logger.info(
                "false-positive floor fired: type=%s n_words=%d",
                fp_notice.type,
                len(results),
            )
            first = results[0]
            results[0] = first.model_copy(
                update={
                    "isCorrect": False,
                    "feedback": [
                        WordFeedback(
                            type="발음 재시도",
                            content=fp_notice.message,
                        )
                    ],
                    "notice": fp_notice,
                }
            )
    return results


def to_drill_pairs(
    feedback: FeedbackResult,
) -> list[DrillPairResponse]:
    """Extract utterance-level drill recommendations from a ``FeedbackResult``.

    Deduplication: identical ``(canonical, realized)`` contrasts that appear
    in multiple DrillPair entries (from different words in the utterance) are
    collapsed into a single entry — example_words lists are merged.

    Sorting: pairs with more example_words entries are surfaced first
    (frequency proxy: a richer bank entry implies a more common contrast).

    Empty example_words entries from the schema are dropped so FE never
    receives a drill with nothing to click.
    """
    if not feedback.drills:
        return []

    # Merge by (canonical, realized) key — preserves first-seen insertion order.
    merged: dict[tuple[str, str], list[str]] = {}
    for drill in feedback.drills:
        key = (drill.canonical, drill.realized)
        # Append only non-empty words; dedupe within the word list for this key.
        existing = merged.setdefault(key, [])
        for word in drill.example_words:
            if word and word not in existing:
                existing.append(word)

    # Sort: more example words → higher priority (likely more common contrast).
    sorted_pairs = sorted(merged.items(), key=lambda kv: len(kv[1]), reverse=True)

    result: list[DrillPairResponse] = []
    for (canonical, realized), words in sorted_pairs:
        if not words:
            # Drop contrasts for which we have no example words at all.
            continue
        result.append(
            DrillPairResponse(
                canonical=canonical,
                realized=realized,
                exampleWords=words,
            )
        )
    return result


__all__ = [
    "to_word_results",
    "to_drill_pairs",
    "SpeechResponse",
    "_classify_skipped_notice",
    "_detect_false_positive_mismatch",
    "_levenshtein_chars",
]

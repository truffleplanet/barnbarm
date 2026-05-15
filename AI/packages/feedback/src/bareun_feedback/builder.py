"""Build :class:`FeedbackResult` from diagnosis output.

One :class:`DiagnosedError` becomes:

  * a :class:`FeedbackMessage` — Korean text rendered from the highest-
    priority template (L1 signature → phonological process → generic).
  * a :class:`HighlightSpan` over the input text's syllable index.
  * (when a drill bank entry exists) a :class:`DrillPair` carrying short
    practice words plus the canonical/realized contrast.

Severity climbs with confidence:
  - GOP gate didn't fire and ASR was confident         → "warn"
  - ASR posterior moderate                              → "info"
  - canonical_posterior is None (no GOP available)     → "info"

The builder doesn't read the audio or recompute anything — it's a pure
function of the diagnosis output, so it can be unit-tested without a
recognizer instance.
"""

from __future__ import annotations

from typing import Literal

from bareun_common.logging_util import get_logger
from bareun_common.schemas import (
    DrillPair,
    FeedbackMessage,
    FeedbackResult,
    HighlightSpan,
)
from bareun_common.taxonomy import (
    ErrorDomain,
    ErrorForm,
    L1Signature,
    PhonologicalProcess,
)
from bareun_scoring.diagnosis import DiagnosedError

from bareun_feedback.templates import (
    DRILL_BANK,
    GENERIC_MESSAGES,
    L1_MESSAGES,
    PROCESS_MESSAGES,
    render_phoneme,
)

logger = get_logger(__name__)

# ASR posterior at/above this we treat the diagnosis as "confident".
_HIGH_CONFIDENCE = 0.75

SurfacePolicy = Literal["l1_only", "l1_plus_process", "all"]


def build_feedback(
    *,
    errors: list[DiagnosedError],
    input_text: str,
    surface_policy: SurfacePolicy = "l1_plus_process",
) -> FeedbackResult:
    """Render messages, highlights, and drills for one utterance.

    ``input_text`` is the learner's prompt text — the source of
    ``HighlightSpan.char_*`` indices. We use canonical_syllable_index
    on each error (which is 0-based over the canonical Hangul output)
    and assume a 1:1 syllable mapping from input to canonical. That's
    true for almost every Korean phonological rule (음절 수 보존);
    edge cases like ㄴ첨가 in compounds are rare enough to accept the
    occasional off-by-one rather than carry full alignment data.

    ``surface_policy`` controls which diagnoses become user-facing
    feedback — a defense against ASR-noise false positives:

      - ``"l1_only"`` (conservative): only errors with a matched
        :class:`L1Signature` produce messages/highlights/drills. Native
        FP audit showed the L1 matcher rate (~14%) is far closer to the
        true learner-error floor than the raw ≥1-error rate (~52%).
      - ``"l1_plus_process"`` (default, WS1): also surface
        :class:`PhonologicalProcess` diagnoses (NASALIZATION /
        LATERALIZATION / ...). LLM 보강 경로가 룰 침묵 시 채워주므로
        false positive 비용이 낮아진 만큼 default를 한 단계 완화.
      - ``"all"``: surface everything, including generic Domain×Form
        fallbacks. Best for debugging, riskiest for end users.
    """
    messages: list[FeedbackMessage] = []
    highlights: list[HighlightSpan] = []
    drills: list[DrillPair] = []

    seen_drill_keys: set[L1Signature | PhonologicalProcess] = set()

    # per-error loop is the hot path — keep DEBUG-and-up out, emit summary
    # below at the function exit (utterance-unit).
    l1_matched_count = 0
    for err in errors:
        if err.tags.l1_signature is not None:
            l1_matched_count += 1
        if not _should_surface(err, surface_policy):
            continue
        msg = _render_message(err, input_text)
        if msg is not None:
            messages.append(msg)

        hl = _render_highlight(err, input_text)
        if hl is not None:
            highlights.append(hl)

        drill = _render_drill(err, seen_drill_keys)
        if drill is not None:
            drills.append(drill)

    logger.info(
        "feedback.build done",
        extra={
            "error_count": len(errors),
            "message_count": len(messages),
            "highlight_count": len(highlights),
            "drill_count": len(drills),
            "l1_matched_count": l1_matched_count,
            "surface_policy": surface_policy,
        },
    )
    return FeedbackResult(messages=messages, highlights=highlights, drills=drills)


# ---------- per-error helpers ----------


def _should_surface(err: DiagnosedError, policy: SurfacePolicy) -> bool:
    """Surface gate keyed off the diagnosis tag set."""
    if policy == "all":
        return True
    if err.tags.l1_signature is not None:
        return True
    if policy == "l1_plus_process" and err.tags.phonological_process is not None:
        return True
    return False



def _render_message(err: DiagnosedError, input_text: str) -> FeedbackMessage | None:
    """Pick the highest-priority template that fits and fill its slots.

    The returned FeedbackMessage carries the full diagnosis context
    (error_form / error_domain / l1_signature / phonological_process /
    canonical / realized / posterior / syllable_index) so downstream
    consumers — most notably the LLM augmentation path in
    BE/ai-service — can branch on classification without re-running
    diagnosis.
    """
    template = _pick_template(err.tags)
    if template is None:
        return None

    syllable = _syllable_text_for(err, input_text)
    text = template.format(
        canonical=render_phoneme(err.op.canon),
        realized=render_phoneme(err.op.realized),
        syllable=syllable,
    )
    return FeedbackMessage(
        text=text,
        severity=_severity_for(err),
        error_form=err.tags.error_form,
        error_domain=err.tags.error_domain,
        l1_signature=err.tags.l1_signature,
        phonological_process=err.tags.phonological_process,
        canonical=err.op.canon,
        realized=err.op.realized,
        posterior=err.asr_posterior,
        syllable_index=err.canonical_syllable_index,
    )


def _pick_template(tags) -> str | None:
    if tags.l1_signature is not None and tags.l1_signature in L1_MESSAGES:
        return L1_MESSAGES[tags.l1_signature]
    if tags.phonological_process is not None and tags.phonological_process in PROCESS_MESSAGES:
        return PROCESS_MESSAGES[tags.phonological_process]
    if tags.error_domain is not None and tags.error_form is not None:
        return GENERIC_MESSAGES.get((tags.error_domain, tags.error_form))
    return None


def _severity_for(err: DiagnosedError) -> str:
    """Map confidence/category onto the FeedbackMessage severity field."""
    if err.tags.error_form == ErrorForm.OMISSION:
        # Missing coda etc. — the learner *didn't* produce something we
        # can argue about; lean toward "warn" so the UI prompts a retry.
        return "warn"
    if err.asr_posterior is not None and err.asr_posterior >= _HIGH_CONFIDENCE:
        return "warn"
    return "info"


def _render_highlight(err: DiagnosedError, input_text: str) -> HighlightSpan | None:
    syl = err.canonical_syllable_index
    if syl is None:
        return None
    # Map syllable index to char index in input_text. We walk only the
    # Hangul characters; skipping spaces / punctuation keeps the index
    # consistent with how `_phoneme_index_to_syllable_index` counted.
    char_pos = _hangul_char_index_at_syllable(input_text, syl)
    if char_pos is None:
        return None
    kind = _highlight_kind_for(err)
    return HighlightSpan(char_start=char_pos, char_end=char_pos + 1, kind=kind)


def _hangul_char_index_at_syllable(text: str, syl_idx: int) -> int | None:
    n_hangul = 0
    for i, ch in enumerate(text):
        cp = ord(ch)
        if 0xAC00 <= cp <= 0xD7A3:
            if n_hangul == syl_idx:
                return i
            n_hangul += 1
    return None


def _highlight_kind_for(err: DiagnosedError) -> str:
    if err.tags.error_form == ErrorForm.OMISSION:
        return "missing"
    if err.tags.error_domain in (
        ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION,
        ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION,
    ):
        return "rule_applied"
    return "mispronounced"


def _render_drill(
    err: DiagnosedError,
    seen: set[L1Signature | PhonologicalProcess],
) -> DrillPair | None:
    """Pick a drill bank entry — at most one per signature/process per
    utterance to avoid overloading the UI when a single mistake repeats.
    """
    key: L1Signature | PhonologicalProcess | None = None
    if err.tags.l1_signature is not None and err.tags.l1_signature in DRILL_BANK:
        key = err.tags.l1_signature
    elif (
        err.tags.phonological_process is not None
        and err.tags.phonological_process in DRILL_BANK
    ):
        key = err.tags.phonological_process
    if key is None or key in seen:
        return None
    seen.add(key)
    return DrillPair(
        canonical=render_phoneme(err.op.canon),
        realized=render_phoneme(err.op.realized),
        example_words=list(DRILL_BANK[key]),
    )


def _syllable_text_for(err: DiagnosedError, input_text: str) -> str:
    """Display string for the {syllable} slot — the learner's own char."""
    if err.canonical_syllable_index is None:
        return input_text
    pos = _hangul_char_index_at_syllable(input_text, err.canonical_syllable_index)
    if pos is None:
        return input_text
    return input_text[pos]


__all__ = ["build_feedback"]

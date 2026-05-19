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
    ConfidenceBand,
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
    LOW_CONFIDENCE_L1_MESSAGES,
    LOW_CONFIDENCE_MESSAGES,
    PAIR_MOTOR_MESSAGES,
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
    surface_policy: SurfacePolicy = "all",
    l1: str | None = None,
) -> FeedbackResult:
    """Render messages, highlights, and drills for one utterance.

    ``input_text`` is the learner's prompt text — the source of
    ``HighlightSpan.char_*`` indices. We use canonical_syllable_index
    on each error (which is 0-based over the canonical Hangul output)
    and assume a 1:1 syllable mapping from input to canonical. That's
    true for almost every Korean phonological rule (음절 수 보존);
    edge cases like ㄴ첨가 in compounds are rare enough to accept the
    occasional off-by-one rather than carry full alignment data.

    Wording strategy (Track-C 2026-05-19): the default policy is
    ``"all"`` so every diagnosed error is eligible to surface. The
    *wording* — not the surface decision — is what branches on whether
    an L1 signature attached:

      - L1 signature present → :data:`L1_MESSAGES` template (targeted,
        contrastive with the learner's L1).
      - No L1 signature, but a :class:`PhonologicalProcess` matched →
        :data:`PROCESS_MESSAGES` (rule-applied universal wording).
      - Neither matched → :data:`GENERIC_MESSAGES` keyed by Domain ×
        Form (e.g. SEGMENTAL_CONSONANT × SUBSTITUTION).

    This restores the original "wav2vec2 + g2pk2 rule-based" comparison
    that B-2's binary filter accidentally suppressed for the L1-mismatched
    majority of diagnoses.

    ``surface_policy`` remains as an env-var-tunable safety valve for QA
    / rollback — it still gates which errors *appear at all*, before
    wording selection:

      - ``"all"`` (default): every diagnosis surfaces; wording branches
        per L1 attach as above. Restores the universal × L1-specific
        coverage the project was designed around.
      - ``"l1_plus_process"`` (legacy WS1 default): hide diagnoses that
        fell through to the generic Domain×Form bucket. Useful if a
        future generic template proves too noisy.
      - ``"l1_only"`` (B-2 conservative default): hide everything that
        didn't match an L1 signature. Last-resort FP-defense floor.
    """
    messages: list[FeedbackMessage] = []
    highlights: list[HighlightSpan] = []
    drills: list[DrillPair] = []
    # Track-W: LOW_CONFIDENCE_ARTICULATION messages are appended *after*
    # the categorical errors so the learner sees the actionable items
    # first. We accumulate them separately and merge at the end.
    low_conf_messages: list[FeedbackMessage] = []
    low_conf_highlights: list[HighlightSpan] = []

    seen_drill_keys: set[L1Signature | PhonologicalProcess] = set()

    # per-error loop is the hot path — keep DEBUG-and-up out, emit summary
    # below at the function exit (utterance-unit).
    l1_matched_count = 0
    low_confidence_count = 0
    for err in errors:
        if err.tags.l1_signature is not None:
            l1_matched_count += 1
        if not _should_surface(err, surface_policy):
            continue

        is_low_conf = (
            err.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
        )
        msg = _render_message(err, input_text, l1=l1)
        hl = _render_highlight(err, input_text)
        if is_low_conf:
            low_confidence_count += 1
            if msg is not None:
                low_conf_messages.append(msg)
            if hl is not None:
                low_conf_highlights.append(hl)
            # No drill for LOW_CONFIDENCE — there's no specific phoneme
            # pair to drill against; the learner is invited to compare
            # with the reference instead.
            continue

        if msg is not None:
            messages.append(msg)

        if hl is not None:
            highlights.append(hl)

        drill = _render_drill(err, seen_drill_keys)
        if drill is not None:
            drills.append(drill)

    # Append low-confidence signals after categorical errors so the
    # learner's eye lands on the actionable items first.
    messages.extend(low_conf_messages)
    highlights.extend(low_conf_highlights)

    logger.info(
        "feedback.build done",
        extra={
            "error_count": len(errors),
            "message_count": len(messages),
            "highlight_count": len(highlights),
            "drill_count": len(drills),
            "l1_matched_count": l1_matched_count,
            "low_confidence_count": low_confidence_count,
            "surface_policy": surface_policy,
        },
    )
    return FeedbackResult(messages=messages, highlights=highlights, drills=drills)


# ---------- per-error helpers ----------


def _should_surface(err: DiagnosedError, policy: SurfacePolicy) -> bool:
    """Surface gate keyed off the diagnosis tag set.

    LOW_CONFIDENCE_ARTICULATION is a Track-W signal that should always
    surface under the default ``"all"`` policy — it complements
    substitution / process / generic feedback rather than competing with
    it. Under the conservative ``"l1_only"`` / ``"l1_plus_process"``
    policies it stays hidden because it isn't an L1- or process-keyed
    diagnosis.
    """
    if err.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION:
        return policy == "all"
    if policy == "all":
        return True
    if err.tags.l1_signature is not None:
        return True
    if policy == "l1_plus_process" and err.tags.phonological_process is not None:
        return True
    return False



def _render_message(
    err: DiagnosedError, input_text: str, *, l1: str | None = None
) -> FeedbackMessage | None:
    """Pick the highest-priority template that fits and fill its slots.

    The returned FeedbackMessage carries the full diagnosis context
    (error_form / error_domain / l1_signature / phonological_process /
    canonical / realized / posterior / syllable_index / confidence_band)
    so downstream consumers — most notably the LLM augmentation path in
    BE/ai-service — can branch on classification without re-running
    diagnosis.
    """
    template = _pick_template(err.tags, l1=l1, op=err.op)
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
        confidence_band=err.tags.confidence_band,
    )


def _pick_template(tags, *, l1: str | None = None, op=None) -> str | None:
    """Select the highest-priority template for this diagnosis.

    Priority (Track-Z 2026-05-19, updated):
      1. ``L1_MESSAGES[l1_signature]`` — L1 matcher fired; most actionable.
      2. ``LOW_CONFIDENCE_L1_MESSAGES`` / ``LOW_CONFIDENCE_MESSAGES`` —
         Track-W foreignness-signal band copy (gentle, comparison-led).
      3. ``PROCESS_MESSAGES[phonological_process]`` — Korean phonological
         rule missed.
      4. ``PAIR_MOTOR_MESSAGES[(canonical, realized)]`` — Track-Z new tier:
         raw (canon, realized) → specific motor cue when no L1 / process
         matched but the phoneme contrast is known.
      5. ``GENERIC_MESSAGES[(domain, form)]`` — final fallback.

    The ``op`` argument is the underlying :class:`AlignOp` carrying canon /
    realized — needed for the new PAIR_MOTOR step. Keeping it optional so
    legacy callers that pass tags only still get fallthroughs 1/2/3/5.
    """
    # Track-W: when an L1 matcher *did* attach to a LOW_CONFIDENCE_ARTICULATION
    # diagnosis we still prefer the L1-keyed wording since it's actionable
    # (e.g. "your L1 lacks this sibilant — practise X"). Falls through to
    # the soft band-keyed copy otherwise.
    if tags.l1_signature is not None and tags.l1_signature in L1_MESSAGES:
        return L1_MESSAGES[tags.l1_signature]
    if tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION:
        band = tags.confidence_band
        if band is None:
            return None
        if l1 is not None:
            override = LOW_CONFIDENCE_L1_MESSAGES.get((l1, band))
            if override is not None:
                return override
        return LOW_CONFIDENCE_MESSAGES.get(band)
    if tags.phonological_process is not None and tags.phonological_process in PROCESS_MESSAGES:
        return PROCESS_MESSAGES[tags.phonological_process]
    # Track-Z: PAIR_MOTOR_MESSAGES fallback for raw phoneme contrasts.
    # Sits before generic Domain×Form so a concrete (canon, realized) pair
    # gets specific motor wording (입 모양 / 혀 위치 / 호기 cue) rather than
    # the generic "입 모양 확인" line.
    if op is not None:
        canon = op.canon
        realized = op.realized
        if canon is not None:
            key = (canon, realized)
            tpl = PAIR_MOTOR_MESSAGES.get(key)
            if tpl is not None:
                return tpl
    if tags.error_domain is not None and tags.error_form is not None:
        return GENERIC_MESSAGES.get((tags.error_domain, tags.error_form))
    return None


def _severity_for(err: DiagnosedError) -> str:
    """Map confidence/category onto the FeedbackMessage severity field.

    Track-W LOW_CONFIDENCE_ARTICULATION is always ``"info"`` — it's a soft
    hint, not a categorical "you made an error" verdict. We keep the
    learner's confidence intact and let the UI decide whether to surface
    it less prominently than warn-level substitution feedback.
    """
    if err.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION:
        return "info"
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
    if err.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION:
        # Soft hint — UI should render this with a less aggressive
        # treatment than ``mispronounced``. New string value kept narrow
        # so FE can match on it explicitly (existing
        # mispronounced/missing/rule_applied highlights are unaffected).
        return "low_confidence"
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

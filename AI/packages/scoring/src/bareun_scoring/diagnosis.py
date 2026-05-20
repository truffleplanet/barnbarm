"""Per-error diagnosis: alignment ops → :class:`DiagnosisTags`.

Combines:
  - alignment shape (substitute/insert/delete/equal+distorted) → :class:`ErrorForm`
  - phoneme features → :class:`ErrorDomain` + sub-tags
  - rule_traces from G2P → :class:`PhonologicalProcess` and the
    `_NONAPPLICATION` flavor of error_domain
  - forced-alignment span scores → :class:`ErrorForm.DISTORTION` for phonemes
    that were acoustically present but degraded in quality

This module produces utterance-level diagnoses; L1 signatures (Part II-C)
are matched separately in :mod:`bareun_feedback.l1_signatures` because
they need the learner's L1 metadata which `bareun-scoring` shouldn't
have to know about.

DISTORTION (Part II-A) fires in two cases:
  1. "equal" alignment op (greedy decode agreed with canonical) but the
     forced-aligned span score is below ``DEFAULT_DISTORTION_SCORE`` —
     the phoneme was produced inside the correct category but acoustically
     degraded (wrong VOT position, formant drift, etc.).
  2. "substitute" op whose GOP ratio exceeded the suppression threshold
     (ASR was nearly indifferent) AND whose canonical forced-align span
     score is below the threshold — both tokens were acoustically marginal
     so a categorical SUBSTITUTION label would be misleading; DISTORTION
     more accurately represents the finding.

When ``forced_align_spans`` is ``None`` (no torchaudio / GPU available),
DISTORTION detection is skipped and behavior is identical to v1.
"""

from __future__ import annotations

import math
import time
import unicodedata
from dataclasses import dataclass
from os import getenv
from typing import TYPE_CHECKING, Final, Literal

if TYPE_CHECKING:
    import numpy as np

from bareun_common.logging_util import get_logger
from bareun_common.schemas import (
    DiagnosisTags,
    ForcedAlignSpan,
    GopScore,
    PhonemeTimestamp,
    PronErrorEvent,
    RuleTrace,
    ScoringResult,
)
from bareun_common.taxonomy import (
    ConfidenceBand,
    ConsonantSubdomain,
    ErrorDomain,
    ErrorForm,
    InsertionKind,
    OmissionPosition,
    PhonologicalProcess,
    UtteranceType,
    VowelSubdomain,
)

from bareun_scoring.alignment import AlignOp, align_phonemes
from bareun_scoring.error_events import alignment_to_events
from bareun_scoring.phoneme_features import (
    CONSONANTS,
    DIPHTHONGS,
    GLIDE_OF,
    LARYNGEAL_GROUP_OF,
    LIQUIDS,
    MONOPHTHONGS,
    NASALS,
    SIBILANTS,
    VOWELS,
    is_consonant,
    is_vowel,
)
from bareun_scoring.phoneme_thresholds import (
    PhonemeThresholdLookup,
    load_phoneme_threshold_lookup,
    phoneme_aware_enabled,
)

logger = get_logger(__name__)


SyllablePosition = Literal["onset", "nucleus", "coda"]


# --- phonological-process classes: count-changing vs count-preserving ---------
#
# A RuleTrace's char_span is projected (in `_phoneme_index_to_process`) onto the
# *surviving* canonical phonemes of that syllable. Whether an alignment error at
# such a position is genuine rule "non-application" depends on whether the rule
# changes the phoneme COUNT:
#
#   * COUNT-PRESERVING rules (e.g. 비음화, 유음화, 경음화, 구개음화, 연음, 평파열음화)
#     map one phoneme onto another. Non-application = the learner kept the
#     pre-rule phoneme -> a SUBSTITUTION (or OMISSION) of the surviving canonical
#     phoneme at that position legitimately reads as PHONOLOGICAL_RULE_NONAPPLICATION.
#
#   * COUNT-CHANGING rules add or remove phonemes, so the (non-)applied phoneme is
#     NOT among the surviving canonical phonemes the span maps to:
#       - DELETION-type (ㅎ탈락, 자음군 단순화, 격음화/ㅎ축약 2->1) REMOVE a phoneme.
#         Non-application = the learner KEPT the removed phoneme -> it surfaces as
#         an EXTRA realized phoneme, i.e. an INSERTION op. A SUBSTITUTION/OMISSION
#         of a *surviving* neighbour is a plain segmental error, unrelated to the
#         rule -- tagging it NONAPPLICATION (and emitting that rule's template) is
#         the 좋아하는 -> 뭐아하는 misdiagnosis bug.
#       - INSERTION-type (ㄴ첨가) ADDS a phoneme. Non-application = the learner
#         dropped the inserted phoneme -> an OMISSION op of that inserted segment.
#
# So for count-changing processes only the count-restoring op kind stays eligible
# for NONAPPLICATION; every other op falls through to normal segmental tagging
# (and its phonological_process is cleared so feedback can't pick the rule template).
_COUNT_CHANGING_PROCESSES: Final[frozenset[PhonologicalProcess]] = frozenset(
    {
        PhonologicalProcess.H_DELETION,
        PhonologicalProcess.CLUSTER_SIMPLIFICATION,
        PhonologicalProcess.ASPIRATION,  # ㅎ + 평음 -> 격음: 2 segments merge to 1
        PhonologicalProcess.N_INSERTION,
    }
)

# For DELETION-type count-changing rules, the kept (un-deleted) phoneme surfaces
# as an extra realized segment -> "insert". For the lone INSERTION-type rule
# (ㄴ첨가) the dropped phoneme surfaces as a missing canonical segment -> "delete".
_NONAPPLICATION_OP_FOR_COUNT_CHANGING: Final[dict[PhonologicalProcess, str]] = {
    PhonologicalProcess.H_DELETION: "insert",
    PhonologicalProcess.CLUSTER_SIMPLIFICATION: "insert",
    PhonologicalProcess.ASPIRATION: "insert",
    PhonologicalProcess.N_INSERTION: "delete",
}


def _is_nonapplication_op(process: PhonologicalProcess, op_kind: str) -> bool:
    """Whether an alignment op at a process-mapped position is genuine
    rule non-application (vs. an unrelated segmental error).

    Count-preserving rules: any substitution/omission of the surviving
    canonical phoneme counts (the learner reverted toward the pre-rule form).
    Count-changing rules: only the count-restoring op kind counts; see the
    ``_COUNT_CHANGING_PROCESSES`` rationale above.
    """
    if process not in _COUNT_CHANGING_PROCESSES:
        return True
    return op_kind == _NONAPPLICATION_OP_FOR_COUNT_CHANGING[process]


# --- false-positive control thresholds ----------------------------------------
#
# Tuned conservatively on the principle that a missed error is recoverable
# (the learner can re-take), but a wrong diagnosis erodes trust in one shot.


def _env_float(name: str, default: float) -> float:
    """Read a float threshold from the environment, falling back to ``default``.

    Used to expose the calibration knobs without forcing redeploys for each
    sweep iteration. Invalid (non-numeric) values are ignored with the
    default returned — we don't want a typo in deployment env to crash the
    whole pipeline.
    """
    raw = getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


# Below this realized-side posterior, the ASR was visibly uncertain about
# the token it emitted; any error diagnosed against that emission is more
# likely to be ASR confusion than learner error.
#
# Calibrated against WS6 golden set (90 utt, 30 native + 20×3 L2). The
# sweep showed posterior in [0.20, 0.55] is essentially flat for L2
# surfaced/utt — the dominant levers are surface_policy and the length /
# error-rate guards below. 0.40 chosen as the safe centre of the
# learner band; raise toward 0.45 only if FP rate spikes.
DEFAULT_MIN_POSTERIOR: float = _env_float("BAREUN_MIN_POSTERIOR", 0.40)

# Epenthetic vowels Japanese learners insert when repairing a Korean closed
# syllable into an open one (xx/uu/oo after most codas, ii after sibilant
# codas). Kept here — not imported from bareun_feedback — because scoring must
# not depend on feedback (the dependency runs the other way). Mirrors
# ``bareun_feedback.l1_signatures.JA_EPENTHETIC_VOWELS``; the L1 *labelling*
# lives in feedback, but the *acoustic* fact "epenthetic vowels are weak
# insertions" is a scoring-side concern that drives the confidence gate below.
_EPENTHETIC_VOWELS: Final[frozenset[str]] = frozenset({"xx", "oo", "uu", "ii"})
# Coda obstruents that, when dropped, surface as a coda→vowel substitution.
_CODA_OBSTRUENTS: Final[frozenset[str]] = frozenset({"k0", "t0", "p0"})

# Below this canonical count, alignment edit ops are too noisy to trust
# (a single substitution in a 1-phoneme utterance is 100% PER but says
# nothing about pronunciation). The whole utterance is skipped.
MIN_CANONICAL_LEN: int = 3

# If realized length deviates from canonical length by more than this
# fraction, the utterance is structurally suspect — likely a reading
# performance issue (cut off, mumbled, restarted) rather than per-phoneme
# pronunciation errors. Better to surface no diagnosis than wrong ones.
#
# Learner-mode relaxation per WS6 sweep: L2 speech systematically exceeds
# the conservative 0.5 fraction (slower tempo, inserted vowels, hesitation)
# and was being skipped wholesale. Raised to 1.0; native FP stays at 0.13/utt
# (well under the 0.25 budget) while L2 surfaced/utt jumps 0.53 → 3.60.
# Override via BAREUN_MAX_LEN_DEVIATION when sweeping.
MAX_LEN_DEVIATION: float = _env_float("BAREUN_MAX_LEN_DEVIATION", 1.0)

# GOP ratio (canonical_posterior / realized_posterior) above which we
# suppress a substitution diagnosis: ASR was nearly indifferent between
# canonical and realized, so a categorical "you said X instead of Y" is
# misleading. Bumped from 0.60 → 0.75 after the native FP audit — a lot
# of native variation lives in the 0.6-0.75 ratio band where the
# categorical diff isn't a real pronunciation error. Raise toward 1.0
# to suppress more aggressively, lower to keep more diagnoses.
DEFAULT_MAX_GOP_RATIO_SUPPRESS: float = 0.75

# If post-confidence-gate diagnoses cover more than this fraction of the
# canonical phonemes, ASR alignment is structurally broken (or the audio
# is far enough off-script that per-phoneme feedback is meaningless).
# The whole utterance is skipped with a reason.
#
# Learner-mode relaxation per WS6 sweep: native read speech rarely
# exceeds 10-15%, but L2 utterances routinely cross 30-50% legitimately
# (heavy accent, not broken alignment). Raised to 0.70 to keep L2
# diagnoses visible while still catching truly broken decodes. Override
# via BAREUN_MAX_ERROR_RATE when sweeping.
MAX_ERROR_RATE: float = _env_float("BAREUN_MAX_ERROR_RATE", 0.70)

# H2 hotfix 2026-05-19 — when the error rate exceeds MAX_ERROR_RATE we
# previously wholesale-dropped every error and the user saw zero feedback
# even when the diagnoses were valid (heavy-accent L2 utterances tipped
# right past 70% and lost everything). We now retain the top-N most
# acoustically confident errors instead so the learner still receives
# actionable surface text. Set to 0 to restore pre-hotfix behaviour.
HIGH_ERROR_RATE_TOP_N: int = int(_env_float("BAREUN_HIGH_ERROR_RATE_TOP_N", 5))

# Forced-align span score (mean log-prob of canonical token) below which
# we tag the phoneme as DISTORTION rather than SUBSTITUTION/equal.
# Native zeroth_korean medians cluster around −0.3 to −0.7; L2 distortion
# audits show degraded realizations scoring below −1.5. Calibrate downward
# (toward −2.0) when learner data is available and FP rate is acceptable.
DEFAULT_DISTORTION_SCORE: float = -1.5


# --- Track-W: confidence-band thresholds --------------------------------------
#
# Discretizes ASR posterior into HIGH / MEDIUM / LOW / VERY_LOW. Cutoffs come
# from Track-U's demo-flow validation (AI/docs/demo-flow-validation-2026-05-19.md),
# where native vs L2 posterior distributions were profiled:
#   - Native posterior mean 0.989; % positions below 0.7 ≈ 1.4%; below 0.5 ≈ 0%.
#   - L2 posterior mean ~0.967; % positions below 0.7 ≈ 4.2% (≈ 3× native);
#     below 0.5 ranges 0.2–0.9% across VI/ZH/JA.
#   - B-class focal cases (subtle articulation) sit in 0.50–0.70.
#   - C-class focal cases (foreign-only signal) sit below 0.50, with the
#     canonical-token posterior also depressed to ~0.23 (model undecided).
#
# Boundary semantics (inclusive lower, exclusive upper):
#   HIGH:     [HIGH_POST,        1.00]
#   MEDIUM:   [LOW_POST,         HIGH_POST)
#   LOW:      [VERY_LOW_POST,    LOW_POST)
#   VERY_LOW: [0.00,             VERY_LOW_POST)
#
# Override via env if calibration data shifts. Keep these aligned with the
# corresponding demo-eval constants in scripts/eval_demo_flow.py.
DEFAULT_CONFIDENCE_HIGH_POST: float = _env_float("BAREUN_CONFIDENCE_HIGH_POST", 0.95)
DEFAULT_CONFIDENCE_LOW_POST: float = _env_float("BAREUN_CONFIDENCE_LOW_POST", 0.70)
DEFAULT_CONFIDENCE_VERY_LOW_POST: float = _env_float(
    "BAREUN_CONFIDENCE_VERY_LOW_POST", 0.50
)


def classify_confidence_band(
    posterior: float | None,
    *,
    high: float = DEFAULT_CONFIDENCE_HIGH_POST,
    low: float = DEFAULT_CONFIDENCE_LOW_POST,
    very_low: float = DEFAULT_CONFIDENCE_VERY_LOW_POST,
) -> ConfidenceBand | None:
    """Map a realized ASR posterior to a coarse confidence band.

    Returns ``None`` when ``posterior`` itself is ``None`` (legacy callers
    that don't pass posteriors). Otherwise produces one of the four
    :class:`ConfidenceBand` members per the Track-W cutoffs.
    """
    if posterior is None:
        return None
    if posterior >= high:
        return ConfidenceBand.HIGH
    if posterior >= low:
        return ConfidenceBand.MEDIUM
    if posterior >= very_low:
        return ConfidenceBand.LOW
    return ConfidenceBand.VERY_LOW


# Spam-protection cap for surfaced LOW_CONFIDENCE_ARTICULATION signals.
# A heavily-foreign utterance can produce many low-posterior positions; we
# don't want the learner buried in soft "less clear" hints. Cap defaults
# follow the Track-U cohort observation: median L2 utterance has ≤3
# positions below 0.7 and ≤1 below 0.5 — values above these caps almost
# certainly indicate a global mismatch better surfaced as a single message.
# Set BAREUN_MAX_LOW_CONFIDENCE_PER_UTT=0 to disable LOW_CONFIDENCE surfacing.
DEFAULT_MAX_LOW_CONFIDENCE_PER_UTT: int = int(
    _env_float("BAREUN_MAX_LOW_CONFIDENCE_PER_UTT", 3)
)
DEFAULT_MAX_VERY_LOW_CONFIDENCE_PER_UTT: int = int(
    _env_float("BAREUN_MAX_VERY_LOW_CONFIDENCE_PER_UTT", 3)
)


@dataclass(frozen=True)
class DiagnosedError:
    """Tags for a single error op, plus enough context to render feedback."""

    op: AlignOp
    tags: DiagnosisTags
    # Position within the canonical syllable (1-indexed initial/medial/coda
    # or None for inserts that don't sit on a canonical position). Useful
    # for downstream highlighting; kept here rather than baked into tags
    # so DiagnosisTags stays the schema documented in Part III.
    canonical_syllable_index: int | None = None
    # onset/nucleus/coda for the canonical phoneme at this op (None for
    # inserts). L1 matchers depend on this — e.g. VI_CODA_LIQUID_LOSS
    # only fires on coda ll, not onset ll.
    canonical_syllable_position: SyllablePosition | None = None
    # ASR posterior at the realized phoneme's emission frame, when
    # available. Higher = more confident the learner produced the
    # token we're diagnosing. None for deletions (no realized phoneme).
    asr_posterior: float | None = None
    # Canonical phoneme's posterior at the same emission frame
    # (substitutions only). When close to ``asr_posterior``, the model
    # was nearly indifferent — the "error" is more likely a phonetic
    # nuance than a categorical swap. None when GOP wasn't computed.
    canonical_posterior: float | None = None
    # Mean log-probability of the canonical phoneme across its forced-aligned
    # frame span. None when forced alignment wasn't run. Values below
    # DEFAULT_DISTORTION_SCORE (−1.5) indicate acoustic degradation (DISTORTION).
    forced_align_score: float | None = None


@dataclass(frozen=True)
class UtteranceDiagnosis:
    """Container for one utterance's diagnosis output."""

    events: list  # list[PronErrorEvent]
    errors: list[DiagnosedError]
    alignment: list[AlignOp]
    # When non-None the whole utterance was rejected by a guard before
    # per-error diagnosis ran. ``errors`` and ``events`` are empty in
    # that case; callers should surface a message about re-recording
    # rather than per-phoneme feedback.
    skipped_reason: str | None = None


# --- main entry ---------------------------------------------------------------


def diagnose_utterance(
    *,
    canonical_phonemes: list[str],
    realized_phonemes: list[str],
    realized_timestamps: list[PhonemeTimestamp],
    canonical_pronunciation: str,
    rule_traces: list[RuleTrace],
    realized_posteriors: list[float] | None = None,
    logits: np.ndarray | None = None,
    emission_frames: list[int] | None = None,
    vocab: dict[str, int] | None = None,
    forced_align_spans: list[ForcedAlignSpan] | None = None,
    min_posterior: float = DEFAULT_MIN_POSTERIOR,
    min_canonical_len: int = MIN_CANONICAL_LEN,
    max_len_deviation: float = MAX_LEN_DEVIATION,
    max_gop_ratio_suppress: float = DEFAULT_MAX_GOP_RATIO_SUPPRESS,
    max_error_rate: float = MAX_ERROR_RATE,
    distortion_score: float = DEFAULT_DISTORTION_SCORE,
    use_forced_boundary_gop: bool = False,
    phoneme_alignment: list | None = None,
    frame_rate_hz: float = 50.0,
    phoneme_threshold_lookup: PhonemeThresholdLookup | None = None,
    confidence_high_post: float = DEFAULT_CONFIDENCE_HIGH_POST,
    confidence_low_post: float = DEFAULT_CONFIDENCE_LOW_POST,
    confidence_very_low_post: float = DEFAULT_CONFIDENCE_VERY_LOW_POST,
    max_low_confidence_per_utt: int = DEFAULT_MAX_LOW_CONFIDENCE_PER_UTT,
    max_very_low_confidence_per_utt: int = DEFAULT_MAX_VERY_LOW_CONFIDENCE_PER_UTT,
) -> UtteranceDiagnosis:
    """Run the full Part II-A/II-B tagging pipeline on a single utterance.

    Parameters
    ----------
    canonical_phonemes:
        Target K-SAMPA sequence — the surface form after G2P, not the
        underlying orthographic form.
    realized_phonemes:
        ASR-decoded K-SAMPA sequence the learner produced.
    realized_timestamps:
        Per-phoneme timestamps for the realized side; used to anchor
        ``PronErrorEvent.time``. Must be the same length as
        ``realized_phonemes`` (and ASR is the source of both).
    canonical_pronunciation:
        Surface 한글 string (G2P pronunciation). Used to map RuleTrace
        ``char_span`` (which is in 한글 character coordinates) to ranges
        on ``canonical_phonemes``.
    rule_traces:
        Phonological rule applications G2P recorded; their ``char_span``
        identifies which canonical syllables were transformed by each rule.
    realized_posteriors:
        ASR posterior of each realized phoneme at its emission frame
        (length must equal ``realized_phonemes``). Substitutions or
        insertions whose ASR posterior is below ``min_posterior`` are
        suppressed — those errors are far more likely to be ASR
        confusion than learner error. Pass ``None`` to disable the
        confidence gate (legacy callers).
    logits, emission_frames, vocab:
        All three together enable GOP-based suppression: at the
        emission frame of each substitution, look up the canonical
        phoneme's posterior; if the ratio canon/realized exceeds
        ``max_gop_ratio_suppress``, ASR was indifferent and the
        diagnosis is likely a fine-articulation distortion rather than
        a categorical error — suppress. Pass any of them as None to
        skip GOP computation.
    forced_align_spans:
        Per-canonical-phoneme forced-alignment results from
        ``bareun_asr.forced_align.ctc_forced_align``. When provided
        (and length matches ``canonical_phonemes``), enables DISTORTION
        detection on two paths:
        (a) "equal" ops whose canonical span score < ``distortion_score``
            → DISTORTION instead of silently skipping,
        (b) suppressed "substitute" ops (high GOP ratio) whose canonical
            span score < ``distortion_score`` → DISTORTION instead of
            fully dropping. Pass ``None`` to skip (legacy behavior).
    min_posterior, min_canonical_len, max_len_deviation,
    max_gop_ratio_suppress, distortion_score:
        False-positive controls; see the module-level constants for
        the defaults' rationale. Caller can override per-utterance.
    use_forced_boundary_gop:
        When ``True`` *and* ``phoneme_alignment`` is provided, replaces
        the single-frame GOP estimate
        (:func:`bareun_scoring.confidence.compute_substitution_gop`)
        with :func:`bareun_scoring.confidence.compute_forced_boundary_gop`,
        which aggregates canonical posteriors across the ground-truth
        phone-timing span. Eliminates soft-boundary contamination for
        short phonemes (< 40 ms). Defaults to ``False`` — production
        behaviour is unchanged until the calibration study in
        ``AI/docs/gop-calibration-baseline.md`` validates the method.
    phoneme_alignment:
        Ground-truth phoneme timing from the AIHub pronunciation-track
        manifest (``phoneme_alignment`` field). Each element may be a
        dict or any object with ``phoneme``, ``start_ms``, ``end_ms``
        attributes. Only used when ``use_forced_boundary_gop=True`` and
        ``logits`` / ``vocab`` are provided. Length must match
        ``canonical_phonemes``.
    frame_rate_hz:
        CTC frame rate used to convert ms timestamps to frame indices.
        Defaults to 50 Hz (wav2vec2-large with 20 ms stride). Only
        relevant when ``use_forced_boundary_gop=True``.
    phoneme_threshold_lookup:
        Optional :class:`PhonemeThresholdLookup` from
        :mod:`bareun_scoring.phoneme_thresholds` — when provided, the
        GOP suppression threshold is read per-phoneme from this table
        instead of using the flat ``max_gop_ratio_suppress`` for every
        substitute op. Missing phonemes fall back to the flat default,
        so backward compatibility is preserved.  Auto-loaded when the
        ``BAREUN_GOP_PHONEME_AWARE`` env flag is set and this argument
        is ``None`` — see :mod:`bareun_scoring.phoneme_thresholds`.
    confidence_high_post, confidence_low_post, confidence_very_low_post:
        Track-W cutoffs (AI/docs/foreignness-signal-2026-05-19.md). Map a
        realized posterior at each canonical position to one of HIGH /
        MEDIUM / LOW / VERY_LOW :class:`ConfidenceBand`. Defaults track
        Track-U's native vs L2 distribution (0.95 / 0.70 / 0.50).
    max_low_confidence_per_utt, max_very_low_confidence_per_utt:
        Caps on how many ``LOW_CONFIDENCE_ARTICULATION`` errors may surface
        from ``op == "equal"`` positions in a single utterance. Spam-protection
        — a heavily-foreign utterance can otherwise produce many soft hints
        that drown out the substitution / process feedback. The most extreme
        (lowest-posterior) positions within each band are kept. Set either
        cap to ``0`` to disable LOW_CONFIDENCE surfacing for that band.

    Returns
    -------
    UtteranceDiagnosis with the full ``alignment`` (for callers that
    want to inspect equal ops too) plus the error stream and per-error
    diagnosis tags. If a utterance-level guard rejects the input,
    ``skipped_reason`` is set and the error/event lists are empty.
    """
    if len(realized_timestamps) != len(realized_phonemes):
        raise ValueError(
            f"realized_phonemes ({len(realized_phonemes)}) and "
            f"realized_timestamps ({len(realized_timestamps)}) must match"
        )
    if realized_posteriors is not None and len(realized_posteriors) != len(
        realized_phonemes
    ):
        raise ValueError(
            f"realized_posteriors ({len(realized_posteriors)}) and "
            f"realized_phonemes ({len(realized_phonemes)}) must match"
        )

    _t_start = time.time()

    # Utterance-level guards: cheaper to reject the whole thing than to
    # emit per-phoneme garbage. Empty error/event lists with a reason.
    skipped = _utterance_guard(
        canonical_phonemes,
        realized_phonemes,
        min_canonical_len=min_canonical_len,
        max_len_deviation=max_len_deviation,
    )
    if skipped is not None:
        logger.info(
            "scoring.diagnose done",
            extra={
                "canonical_len": len(canonical_phonemes),
                "realized_len": len(realized_phonemes),
                "error_count": 0,
                "skipped_reason": skipped,
                "elapsed_ms": int((time.time() - _t_start) * 1000),
            },
        )
        return UtteranceDiagnosis(
            events=[], errors=[], alignment=[], skipped_reason=skipped
        )

    ops = align_phonemes(canonical_phonemes, realized_phonemes)
    events = alignment_to_events(ops, realized_timestamps)

    # Optional GOP-based suppression. Done once per utterance against
    # the alignment we just produced. The per-op gate below treats absent
    # GOP as "no gate" — but unlike before we emit a DEBUG line classifying
    # *why* GOP was skipped so operators can distinguish missing logits vs.
    # missing emission_frames vs. missing vocab.
    #
    # Two paths:
    #   A) use_forced_boundary_gop=True + phoneme_alignment provided
    #      → compute_forced_boundary_gop (averages over ground-truth span)
    #   B) default (use_forced_boundary_gop=False or no phoneme_alignment)
    #      → compute_substitution_gop (single emission frame, soft-boundary)
    # Both return objects with the same .ratio, .canonical_posterior,
    # .realized_posterior interface consumed by the gate logic below.
    gop_by_align_idx = {}
    _gop_method_used = "none"
    if logits is not None and vocab is not None:
        if use_forced_boundary_gop and phoneme_alignment is not None:
            from bareun_scoring.confidence import compute_forced_boundary_gop

            try:
                gop_by_align_idx = compute_forced_boundary_gop(
                    logits=logits,
                    alignment=ops,
                    vocab=vocab,
                    phoneme_alignment=phoneme_alignment,
                    frame_rate_hz=frame_rate_hz,
                    emission_frames=emission_frames,
                )
                _gop_method_used = "forced_boundary"
            except Exception as _fb_err:
                # Degraded gracefully: fall back to soft-boundary if anything
                # goes wrong (e.g. phoneme_alignment length mismatch at runtime).
                logger.warning(
                    "forced_boundary_gop failed — falling back to soft-boundary GOP",
                    extra={"error": str(_fb_err)},
                )
                if emission_frames is not None:
                    from bareun_scoring.confidence import compute_substitution_gop

                    gop_by_align_idx = compute_substitution_gop(
                        logits=logits,
                        emission_frames=emission_frames,
                        alignment=ops,
                        vocab=vocab,
                    )
                    _gop_method_used = "soft_boundary_fallback"
        elif emission_frames is not None:
            from bareun_scoring.confidence import compute_substitution_gop

            gop_by_align_idx = compute_substitution_gop(
                logits=logits,
                emission_frames=emission_frames,
                alignment=ops,
                vocab=vocab,
            )
            _gop_method_used = "soft_boundary"
        else:
            logger.debug(
                "GOP gate skipped — emission_frames missing and forced_boundary not requested",
                extra={
                    "use_forced_boundary_gop": use_forced_boundary_gop,
                    "has_phoneme_alignment": phoneme_alignment is not None,
                    "canonical_len": len(canonical_phonemes),
                },
            )
    else:
        logger.debug(
            "GOP gate skipped — missing input(s)",
            extra={
                "has_logits": logits is not None,
                "has_emission_frames": emission_frames is not None,
                "has_vocab": vocab is not None,
                "canonical_len": len(canonical_phonemes),
            },
        )
    logger.debug(
        "GOP method selected",
        extra={"gop_method": _gop_method_used, "n_gop_ops": len(gop_by_align_idx)},
    )

    # Lazy phoneme-aware lookup. Two ways to enable:
    #   1. Caller passes ``phoneme_threshold_lookup=<lookup>`` directly.
    #   2. Env ``BAREUN_GOP_PHONEME_AWARE=1`` is set — we load the default
    #      bundled table.  Either way the lookup defaults to the flat
    #      heuristic for unseen phonemes, so behaviour degrades gracefully.
    _phon_lookup = phoneme_threshold_lookup
    if _phon_lookup is None and phoneme_aware_enabled():
        try:
            _phon_lookup = load_phoneme_threshold_lookup(
                default_threshold=max_gop_ratio_suppress
            )
            logger.debug(
                "phoneme-aware GOP thresholds enabled",
                extra={
                    "n_phonemes": len(_phon_lookup),
                    "default": _phon_lookup.default_threshold,
                },
            )
        except Exception as _e:
            logger.warning(
                "phoneme-aware GOP load failed — staying on flat threshold",
                extra={"error": f"{type(_e).__name__}: {_e}"},
            )
            _phon_lookup = None

    def _gop_threshold_for(canon: str | None) -> float:
        if _phon_lookup is None or canon is None:
            return max_gop_ratio_suppress
        return _phon_lookup.get(canon)

    char_to_phon_range = _build_char_to_phoneme_ranges(canonical_pronunciation)
    phoneme_to_process = _phoneme_index_to_process(
        rule_traces, char_to_phon_range, len(canonical_phonemes)
    )
    syllable_index_of = _phoneme_index_to_syllable_index(canonical_pronunciation)
    syllable_position_of = _phoneme_index_to_syllable_position(canonical_pronunciation)

    # Build canon_idx → ForcedAlignSpan lookup when spans are valid.
    span_by_canon: dict[int, ForcedAlignSpan] = {}
    if (
        forced_align_spans is not None
        and len(forced_align_spans) == len(canonical_phonemes)
    ):
        span_by_canon = {i: s for i, s in enumerate(forced_align_spans)}

    errors: list[DiagnosedError] = []
    # Track-W: candidates for LOW_CONFIDENCE_ARTICULATION on equal-op
    # positions. Collected here, then capped + surfaced at the end so the
    # most extreme (lowest-posterior) positions per band are kept and the
    # learner isn't drowned in soft hints. Tuple = (posterior, DiagnosedError).
    low_confidence_candidates: list[tuple[float, DiagnosedError]] = []
    for ai, op in enumerate(ops):
        if op.op == "equal":
            # DISTORTION path (a): greedy decode agreed with canonical but
            # forced alignment shows the acoustic quality was poor.
            if op.canon_idx is not None and op.canon_idx in span_by_canon:
                span = span_by_canon[op.canon_idx]
                if span.score < distortion_score:
                    syl = (
                        syllable_index_of[op.canon_idx]
                        if op.canon_idx < len(syllable_index_of)
                        else None
                    )
                    pos: SyllablePosition | None = (
                        syllable_position_of[op.canon_idx]
                        if op.canon_idx < len(syllable_position_of)
                        else None
                    )
                    eq_post = (
                        realized_posteriors[op.real_idx]
                        if (
                            realized_posteriors is not None
                            and op.real_idx is not None
                            and op.real_idx < len(realized_posteriors)
                        )
                        else None
                    )
                    eq_band = classify_confidence_band(
                        eq_post,
                        high=confidence_high_post,
                        low=confidence_low_post,
                        very_low=confidence_very_low_post,
                    )
                    dist_tags = _diagnose_distortion(op.canon)
                    if eq_band is not None:
                        dist_tags = dist_tags.model_copy(
                            update={"confidence_band": eq_band}
                        )
                    errors.append(
                        DiagnosedError(
                            op=op,
                            tags=dist_tags,
                            canonical_syllable_index=syl,
                            canonical_syllable_position=pos,
                            asr_posterior=eq_post,
                            forced_align_score=span.score,
                        )
                    )
                    continue

            # Track-W LOW_CONFIDENCE_ARTICULATION path: canonical was matched
            # but the ASR posterior at this position is in the LOW or
            # VERY_LOW band. Collect as candidate; cap applied below.
            eq_post = (
                realized_posteriors[op.real_idx]
                if (
                    realized_posteriors is not None
                    and op.real_idx is not None
                    and op.real_idx < len(realized_posteriors)
                )
                else None
            )
            eq_band = classify_confidence_band(
                eq_post,
                high=confidence_high_post,
                low=confidence_low_post,
                very_low=confidence_very_low_post,
            )
            if (
                eq_band in (ConfidenceBand.LOW, ConfidenceBand.VERY_LOW)
                and eq_post is not None
            ):
                syl_lc = (
                    syllable_index_of[op.canon_idx]
                    if op.canon_idx is not None
                    and op.canon_idx < len(syllable_index_of)
                    else None
                )
                pos_lc: SyllablePosition | None = (
                    syllable_position_of[op.canon_idx]
                    if op.canon_idx is not None
                    and op.canon_idx < len(syllable_position_of)
                    else None
                )
                # Canonical posterior on equal ops equals the realized
                # posterior (same token) when GOP wasn't run; the GOP gate
                # only fires on substitutions, so we can't compute a
                # native-gap proxy here. Leave canonical_posterior=None.
                low_confidence_candidates.append(
                    (
                        eq_post,
                        DiagnosedError(
                            op=op,
                            tags=_diagnose_low_confidence(eq_band),
                            canonical_syllable_index=syl_lc,
                            canonical_syllable_position=pos_lc,
                            asr_posterior=eq_post,
                            canonical_posterior=None,
                            forced_align_score=None,
                        ),
                    )
                )
            continue

        # ASR confidence at this op's realized side (None for deletions).
        asr_post = (
            realized_posteriors[op.real_idx]
            if (
                realized_posteriors is not None
                and op.real_idx is not None
                and op.real_idx < len(realized_posteriors)
            )
            else None
        )

        # Confidence gate: low-posterior substitutions/insertions are far
        # more likely ASR confusion than learner error. Suppress them.
        # Deletions skip this gate — there's no realized phoneme to score,
        # and a missing-coda diagnosis doesn't depend on ASR's confidence
        # in a token it didn't emit.
        #
        # ja-epenthesis-uu 후속: epenthesis-shaped ops are EXEMPT. The whole
        # point of an epenthetic vowel is that it's a weak, short insertion —
        # the ASR posterior on it is expected to be low, so the generic gate
        # was silently dropping exactly the Japanese coda-loss+epenthesis
        # signal we need to surface. The exemption is deliberately narrow (only
        # the epenthesis fingerprint, not arbitrary low-confidence subs) so it
        # can't manufacture native false positives: native speakers don't
        # append epenthetic vowels to codas or replace codas with them. Two
        # shapes qualify:
        #   (1) a vowel INSERTION whose realized vowel ∈ _EPENTHETIC_VOWELS, and
        #   (2) a coda-consonant → _EPENTHETIC_VOWELS SUBSTITUTION (the shape
        #       jiwer collapses a dropped-coda+epenthesis pair into).
        if (
            asr_post is not None
            and asr_post < min_posterior
            and op.op in ("substitute", "insert")
            and not _is_epenthesis_shaped_op(op, syllable_position_of)
        ):
            continue

        # GOP gate: when the canonical phoneme's posterior is close to
        # the realized phoneme's, ASR was indifferent — the categorical
        # diff is likely articulation drift, not a categorical error.
        # Only fires for substitutions (insertion has no canonical
        # counterpart at the same frame; deletion has no emission frame).
        gop = gop_by_align_idx.get(ai)
        canon_post: float | None = None
        # Track-W: classify the realized posterior into a band so it can
        # be propagated onto every DiagnosedError. None for deletions.
        op_band = classify_confidence_band(
            asr_post,
            high=confidence_high_post,
            low=confidence_low_post,
            very_low=confidence_very_low_post,
        )
        if gop is not None:
            canon_post = gop.canonical_posterior
            if op.op == "substitute" and gop.ratio >= _gop_threshold_for(op.canon):
                # DISTORTION path (b): GOP says ASR was nearly indifferent;
                # if forced alignment also shows poor canonical span quality,
                # the phoneme was acoustically degraded — tag as DISTORTION.
                if op.canon_idx is not None and op.canon_idx in span_by_canon:
                    span = span_by_canon[op.canon_idx]
                    if span.score < distortion_score:
                        syl = (
                            syllable_index_of[op.canon_idx]
                            if op.canon_idx < len(syllable_index_of)
                            else None
                        )
                        pos_gop: SyllablePosition | None = (
                            syllable_position_of[op.canon_idx]
                            if op.canon_idx < len(syllable_position_of)
                            else None
                        )
                        dist_tags_gop = _diagnose_distortion(op.canon)
                        if op_band is not None:
                            dist_tags_gop = dist_tags_gop.model_copy(
                                update={"confidence_band": op_band}
                            )
                        errors.append(
                            DiagnosedError(
                                op=op,
                                tags=dist_tags_gop,
                                canonical_syllable_index=syl,
                                canonical_syllable_position=pos_gop,
                                asr_posterior=asr_post,
                                canonical_posterior=canon_post,
                                forced_align_score=span.score,
                            )
                        )
                continue

        syl = (
            syllable_index_of[op.canon_idx]
            if op.canon_idx is not None and op.canon_idx < len(syllable_index_of)
            else None
        )
        pos = (
            syllable_position_of[op.canon_idx]
            if op.canon_idx is not None and op.canon_idx < len(syllable_position_of)
            else None
        )
        tags = _diagnose_op(op, phoneme_to_process, pos)
        if op_band is not None:
            tags = tags.model_copy(update={"confidence_band": op_band})
        fa_score: float | None = None
        if op.canon_idx is not None and op.canon_idx in span_by_canon:
            fa_score = span_by_canon[op.canon_idx].score
        errors.append(
            DiagnosedError(
                op=op,
                tags=tags,
                canonical_syllable_index=syl,
                canonical_syllable_position=pos,
                asr_posterior=asr_post,
                canonical_posterior=canon_post,
                forced_align_score=fa_score,
            )
        )

    # Final guard: too many surviving errors → ASR alignment is broken
    # (or audio off-script). Empirically a native speaker on a known
    # script rarely produces more than ~15% per-phoneme error events;
    # crossing 30% AND ≥3 errors almost always means we should bail
    # rather than emit garbage. The min-count clause prevents short
    # utterances (where a single error trivially exceeds 30%) from
    # being thrown out — those single-error cases are exactly what we
    # want to surface.
    #
    # H2 hotfix (2026-05-19): the wholesale-drop on high error rate was
    # silencing real diagnoses in heavy-accent L2 utterances — production
    # surfaced zero feedback as a result. We now degrade to a top-N
    # truncation when ``HIGH_ERROR_RATE_TOP_N > 0``: keep the N most
    # acoustically confident errors (highest ASR posterior; substitution
    # ops with low canonical posterior preferred over insertions) and
    # surface them with a ``skipped_reason`` that records the truncation.
    # Set ``BAREUN_HIGH_ERROR_RATE_TOP_N=0`` to restore the legacy
    # wholesale-drop behaviour.
    if (
        canonical_phonemes
        and len(errors) >= 3
        and len(errors) / len(canonical_phonemes) > max_error_rate
    ):
        _high_err_reason = (
            f"high error rate ({len(errors)}/{len(canonical_phonemes)} "
            f"= {len(errors)/len(canonical_phonemes):.0%}) — likely "
            "ASR misalignment or audio off-script"
        )
        if HIGH_ERROR_RATE_TOP_N > 0:
            # Rank by ASR posterior descending — highest-confidence errors
            # are the most defensible diagnoses to surface. Ties broken by
            # whether canonical_posterior is unusually low (GOP gap → the
            # learner clearly missed the target phoneme) so substitutions
            # against indifferent ASR get deprioritized.
            def _err_rank(e: DiagnosedError) -> tuple:
                ap = e.asr_posterior if e.asr_posterior is not None else 0.0
                cp = (
                    e.canonical_posterior
                    if e.canonical_posterior is not None
                    else 1.0
                )
                # Higher ap, lower cp first → (-ap, cp) sorts ascending correctly.
                return (-ap, cp)

            top_n = sorted(errors, key=_err_rank)[: HIGH_ERROR_RATE_TOP_N]
            # Preserve the alignment order so downstream rendering matches
            # the read-order the learner heard.
            kept_pairs = {(e.op.canon_idx, e.op.real_idx, e.op.op) for e in top_n}
            ordered_top = [
                e
                for e in errors
                if (e.op.canon_idx, e.op.real_idx, e.op.op) in kept_pairs
            ]
            kept_keys = {(e.op.canon_idx, e.op.real_idx, e.op.op) for e in ordered_top}
            truncated_events = [
                ev
                for op, ev in zip(
                    (o for o in ops if o.op != "equal"), events, strict=True
                )
                if (op.canon_idx, op.real_idx, op.op) in kept_keys
            ]
            logger.info(
                "scoring.diagnose done",
                extra={
                    "canonical_len": len(canonical_phonemes),
                    "realized_len": len(realized_phonemes),
                    "error_count": len(ordered_top),
                    "skipped_reason": "high_error_rate_truncated",
                    "raw_error_count": len(errors),
                    "kept_top_n": HIGH_ERROR_RATE_TOP_N,
                    "elapsed_ms": int((time.time() - _t_start) * 1000),
                },
            )
            return UtteranceDiagnosis(
                events=truncated_events,
                errors=ordered_top,
                alignment=ops,
                skipped_reason=None,
            )

        logger.info(
            "scoring.diagnose done",
            extra={
                "canonical_len": len(canonical_phonemes),
                "realized_len": len(realized_phonemes),
                "error_count": 0,
                "skipped_reason": "high_error_rate",
                "raw_error_count": len(errors),
                "elapsed_ms": int((time.time() - _t_start) * 1000),
            },
        )
        return UtteranceDiagnosis(
            events=[],
            errors=[],
            alignment=ops,
            skipped_reason=_high_err_reason,
        )

    # Filter events to mirror the kept errors. ``events`` and the non-equal
    # ops are 1:1 in order; we keep an event iff its op survived the gate.
    kept_keys = {(e.op.canon_idx, e.op.real_idx, e.op.op) for e in errors}
    filtered_events = [
        ev
        for op, ev in zip(
            (o for o in ops if o.op != "equal"), events, strict=True
        )
        if (op.canon_idx, op.real_idx, op.op) in kept_keys
    ]

    # Track-W: merge LOW_CONFIDENCE_ARTICULATION candidates with caps.
    # Done after the high-error-rate guard so a heavily-mismatched utt
    # that's already truncated isn't padded with extra soft hints. The
    # most extreme (lowest-posterior) positions per band are kept so the
    # learner sees the strongest signals first. Substitution / process /
    # generic errors keep priority — low-confidence complements them.
    if low_confidence_candidates:
        very_low_cands = [
            (p, e)
            for (p, e) in low_confidence_candidates
            if e.tags.confidence_band == ConfidenceBand.VERY_LOW
        ]
        low_cands = [
            (p, e)
            for (p, e) in low_confidence_candidates
            if e.tags.confidence_band == ConfidenceBand.LOW
        ]
        very_low_kept = sorted(very_low_cands, key=lambda pe: pe[0])[
            : max(0, max_very_low_confidence_per_utt)
        ]
        low_kept = sorted(low_cands, key=lambda pe: pe[0])[
            : max(0, max_low_confidence_per_utt)
        ]
        kept_ids = {id(e) for _, e in (very_low_kept + low_kept)}
        ordered_lc = [
            e for (_, e) in low_confidence_candidates if id(e) in kept_ids
        ]
        if ordered_lc:
            errors = errors + ordered_lc
        logger.debug(
            "scoring.diagnose low_confidence",
            extra={
                "candidates": len(low_confidence_candidates),
                "very_low_kept": len(very_low_kept),
                "low_kept": len(low_kept),
                "max_low_confidence_per_utt": max_low_confidence_per_utt,
                "max_very_low_confidence_per_utt": max_very_low_confidence_per_utt,
            },
        )

    logger.info(
        "scoring.diagnose done",
        extra={
            "canonical_len": len(canonical_phonemes),
            "realized_len": len(realized_phonemes),
            "error_count": len(errors),
            "event_count": len(filtered_events),
            "skipped_reason": None,
            "elapsed_ms": int((time.time() - _t_start) * 1000),
        },
    )

    return UtteranceDiagnosis(
        events=filtered_events, errors=errors, alignment=ops, skipped_reason=None
    )


def _utterance_guard(
    canonical: list[str],
    realized: list[str],
    *,
    min_canonical_len: int,
    max_len_deviation: float,
) -> str | None:
    """Cheap rejection rules. Returns a reason string when rejected."""
    if len(canonical) < min_canonical_len:
        return f"canonical too short ({len(canonical)} phonemes)"
    if not realized:
        return "realized empty (no audio?)"
    longest = max(len(canonical), len(realized))
    diff = abs(len(canonical) - len(realized)) / longest
    if diff > max_len_deviation:
        return (
            f"length deviation {diff:.0%} (canonical={len(canonical)}, "
            f"realized={len(realized)}); likely reading-performance issue"
        )
    return None


# --- per-op diagnosis ---------------------------------------------------------


def _diagnose_op(
    op: AlignOp,
    phoneme_to_process: list[PhonologicalProcess | None],
    syllable_position: SyllablePosition | None = None,
) -> DiagnosisTags:
    form = _form_of(op)

    process = (
        phoneme_to_process[op.canon_idx]
        if op.canon_idx is not None and op.canon_idx < len(phoneme_to_process)
        else None
    )

    domain, cons_sub, vowel_sub, omit_pos, ins_kind = _domain_of(
        op, process, syllable_position
    )

    # Clear the process tag for ops that aren't genuine non-application of a
    # count-changing rule (substitution/omission of a surviving canonical
    # phoneme). Otherwise feedback's template picker would still surface that
    # rule's wording (e.g. "ㅎ 탈락") for what is a plain segmental error.
    if process is not None and not _is_nonapplication_op(process, op.op):
        process = None

    return DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=process,
        error_form=form,
        error_domain=domain,
        l1_signature=None,  # filled in by bareun-feedback's L1 matcher
        omission_position=omit_pos,
        insertion_kind=ins_kind,
        consonant_subdomain=cons_sub,
        vowel_subdomain=vowel_sub,
    )


def _diagnose_distortion(phoneme: str | None) -> DiagnosisTags:
    """Minimal tags for DISTORTION: canonical was acoustically degraded.

    Domain is segmental (consonant or vowel) based on the canonical phoneme.
    Sub-tags are not set — forced alignment alone can't distinguish e.g.
    VOT shift from place drift; those require formant analysis.
    """
    domain = (
        ErrorDomain.SEGMENTAL_CONSONANT
        if phoneme and is_consonant(phoneme)
        else ErrorDomain.SEGMENTAL_VOWEL
    )
    return DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=None,
        error_form=ErrorForm.DISTORTION,
        error_domain=domain,
        l1_signature=None,
        omission_position=None,
        insertion_kind=None,
        consonant_subdomain=None,
        vowel_subdomain=None,
    )


def _diagnose_low_confidence(band: ConfidenceBand) -> DiagnosisTags:
    """Track-W: tags for a LOW_CONFIDENCE_ARTICULATION signal.

    The canonical phoneme matched (alignment op was ``equal``) but the ASR
    posterior at that position is in the LOW or VERY_LOW band — the model
    isn't confident the realization was native-like. K-SAMPA can't pin the
    foreign articulation to a specific token, so we surface the position
    with a soft "less clear here" framing rather than a categorical
    substitution. See ``AI/docs/foreignness-signal-2026-05-19.md``.

    ``error_form`` is intentionally left ``None`` — there's no
    substitution / omission / insertion / distortion edit to describe.
    Downstream consumers branch on
    ``error_domain == LOW_CONFIDENCE_ARTICULATION``.
    """
    return DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=None,
        error_form=None,
        error_domain=ErrorDomain.LOW_CONFIDENCE_ARTICULATION,
        l1_signature=None,
        omission_position=None,
        insertion_kind=None,
        consonant_subdomain=None,
        vowel_subdomain=None,
        confidence_band=band,
    )


def _form_of(op: AlignOp) -> ErrorForm:
    return {
        "substitute": ErrorForm.SUBSTITUTION,
        "insert": ErrorForm.INSERTION,
        "delete": ErrorForm.OMISSION,
    }[op.op]


def _is_epenthesis_shaped_op(
    op: AlignOp,
    syllable_position_of: list[SyllablePosition | None],
) -> bool:
    """True if ``op`` looks like Japanese open-syllable epenthesis.

    Two shapes count (see the confidence-gate comment in
    :func:`diagnose_utterance`):

      * a vowel **INSERTION** whose realized vowel is an epenthetic vowel, or
      * a coda-consonant → epenthetic-vowel **SUBSTITUTION** — the form
        ``jiwer`` collapses a dropped-coda + epenthesis pair into.

    Used only to exempt these from the low-posterior confidence gate, since
    epenthetic vowels are acoustically weak by nature. Intentionally narrow:
    deletions and any other substitution shape are not epenthesis-shaped.
    """
    if op.op == "insert":
        return op.realized in _EPENTHETIC_VOWELS
    if op.op == "substitute":
        if op.realized not in _EPENTHETIC_VOWELS:
            return False
        if op.canon not in CONSONANTS:
            return False
        pos = (
            syllable_position_of[op.canon_idx]
            if op.canon_idx is not None and op.canon_idx < len(syllable_position_of)
            else None
        )
        return pos == "coda"
    return False


def _domain_of(
    op: AlignOp,
    process: PhonologicalProcess | None,
    syllable_position: SyllablePosition | None = None,
) -> tuple[
    ErrorDomain,
    ConsonantSubdomain | None,
    VowelSubdomain | None,
    OmissionPosition | None,
    InsertionKind | None,
]:
    """Decide error_domain + sub-tags. ``process`` (if non-None) tilts
    the diagnosis toward `_NONAPPLICATION` — when G2P said a rule should
    have applied at this canonical position and the learner's surface
    didn't reflect it, that's the dominant story.

    But that only holds when the alignment op is consistent with NOT applying
    the rule (see ``_is_nonapplication_op``). For count-changing rules (ㅎ탈락,
    자음군 단순화, 격음화, ㄴ첨가) a substitution/omission of a *surviving* canonical
    phoneme is an ordinary segmental error, not non-application — falling
    through to segmental tagging avoids the 좋아하는 -> 뭐아하는 "ㅎ 탈락" misdiagnosis.
    """
    if process is not None and _is_nonapplication_op(process, op.op):
        # The rule was *supposed* to apply here and the learner's output
        # disagrees in a way consistent with the rule not firing. Tag as
        # nonapplication regardless of segmental shape.
        return (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, None, None, None, None)

    if op.op == "substitute":
        return _domain_for_substitute(op)
    if op.op == "delete":
        return _domain_for_delete(op, syllable_position)
    if op.op == "insert":
        return _domain_for_insert(op)
    raise AssertionError(f"unhandled op: {op.op}")  # pragma: no cover


def _domain_for_substitute(
    op: AlignOp,
) -> tuple[
    ErrorDomain,
    ConsonantSubdomain | None,
    VowelSubdomain | None,
    OmissionPosition | None,
    InsertionKind | None,
]:
    canon, real = op.canon, op.realized
    assert canon is not None and real is not None

    canon_c, canon_v = is_consonant(canon), is_vowel(canon)
    real_c, real_v = is_consonant(real), is_vowel(real)

    if canon_c and real_c:
        return (ErrorDomain.SEGMENTAL_CONSONANT, _consonant_subdomain(canon, real),
                None, None, None)
    if canon_v and real_v:
        return (ErrorDomain.SEGMENTAL_VOWEL, None, _vowel_subdomain(canon, real),
                None, None)
    # C↔V swap is a rare edit-distance artifact (or a true CV-syllable
    # restructuring in heavy L1 interference). Tag as syllable structure.
    return (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, None, None, None, None)


def _consonant_subdomain(canon: str, real: str) -> ConsonantSubdomain | None:
    if canon in LARYNGEAL_GROUP_OF and real in LARYNGEAL_GROUP_OF:
        # Same triplet (e.g. k0↔kk↔kh) — canonical 3-way confusion.
        if LARYNGEAL_GROUP_OF[canon] == LARYNGEAL_GROUP_OF[real]:
            return ConsonantSubdomain.LARYNGEAL_3WAY
    if canon in SIBILANTS and real in SIBILANTS:
        return ConsonantSubdomain.SIBILANT
    if canon in LIQUIDS or real in LIQUIDS:
        return ConsonantSubdomain.LIQUID_VARIANT
    return None


def _vowel_subdomain(canon: str, real: str) -> VowelSubdomain | None:
    if canon in MONOPHTHONGS and real in MONOPHTHONGS:
        return VowelSubdomain.MONOPHTHONG
    if canon in DIPHTHONGS or real in DIPHTHONGS:
        return VowelSubdomain.DIPHTHONG_GLIDE
    return VowelSubdomain.VOWEL_QUALITY


def _domain_for_delete(
    op: AlignOp,
    syllable_position: SyllablePosition | None = None,
) -> tuple[
    ErrorDomain,
    ConsonantSubdomain | None,
    VowelSubdomain | None,
    OmissionPosition | None,
    InsertionKind | None,
]:
    assert op.canon is not None
    if is_consonant(op.canon):
        omit = (
            OmissionPosition.INITIAL_OMISSION
            if syllable_position == "onset"
            else OmissionPosition.CODA_OMISSION
            if syllable_position == "coda"
            else OmissionPosition.CODA_OMISSION
        )
        return (ErrorDomain.SEGMENTAL_CONSONANT, None, None, omit, None)
    return (ErrorDomain.SEGMENTAL_VOWEL, None, None,
            OmissionPosition.MEDIAL_OMISSION, None)


def _domain_for_insert(
    op: AlignOp,
) -> tuple[
    ErrorDomain,
    ConsonantSubdomain | None,
    VowelSubdomain | None,
    OmissionPosition | None,
    InsertionKind | None,
]:
    assert op.realized is not None
    if is_vowel(op.realized):
        # Vowel epenthesis: Japanese-style open-syllable repair — the
        # poster-child for SUPRASEGMENTAL_SYLLABLE_STRUCTURE.
        kind = (
            InsertionKind.GLIDE_INSERTION
            if op.realized in GLIDE_OF
            else InsertionKind.VOWEL_EPENTHESIS
        )
        return (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, None, None, None, kind)
    return (ErrorDomain.SEGMENTAL_CONSONANT, None, None, None,
            InsertionKind.CONSONANT_INSERTION)


# --- char_span ↔ phoneme index mapping ---------------------------------------


def _build_char_to_phoneme_ranges(pronunciation: str) -> list[tuple[int, int]]:
    """For each character in ``pronunciation``, return ``(phon_start, phon_end)``.

    Hangul syllables decompose to 2 (initial+medial) or 3 (with coda)
    K-SAMPA phonemes, except initial ㅇ which is silent (no onset
    phoneme emitted). Non-Hangul characters get an empty range.

    The returned list aligns 1:1 with ``pronunciation`` (string index)
    so a RuleTrace's ``char_span = (s, e)`` half-open range translates
    to ``(ranges[s][0], ranges[e-1][1])`` on the phoneme axis.
    """
    nfd = unicodedata.normalize("NFD", pronunciation)

    # Walk the NFD string, accumulating phoneme count per source character.
    # The original (composed) string may differ in length from NFD, so we
    # rebuild iteratively by counting NFD codepoints belonging to each
    # composed character.
    out: list[tuple[int, int]] = []
    cursor = 0  # phoneme cursor
    nfd_idx = 0
    for ch in pronunciation:
        cp = ord(ch)
        if 0xAC00 <= cp <= 0xD7A3:
            # Composed Hangul syllable. NFD splits it into 2 or 3 codepoints.
            n_jamo = 3 if (cp - 0xAC00) % 28 != 0 else 2
            phons = 0
            for _ in range(n_jamo):
                if nfd_idx >= len(nfd):
                    break
                jc = nfd[nfd_idx]
                jcp = ord(jc)
                nfd_idx += 1
                # Initial ㅇ is silent; nuclei always count; codas always count.
                if 0x1100 <= jcp <= 0x1112:
                    if jc != "ᄋ":
                        phons += 1
                elif 0x1161 <= jcp <= 0x1175 or 0x11A8 <= jcp <= 0x11C2:
                    phons += 1
            out.append((cursor, cursor + phons))
            cursor += phons
        else:
            # Non-Hangul (space, punctuation, latin). Skip in NFD too.
            # Most decompose to themselves so nfd_idx and the source char
            # advance together.
            if nfd_idx < len(nfd) and nfd[nfd_idx] == ch:
                nfd_idx += 1
            out.append((cursor, cursor))
    return out


def _phoneme_index_to_process(
    rule_traces: list[RuleTrace],
    char_to_phon: list[tuple[int, int]],
    n_phonemes: int,
) -> list[PhonologicalProcess | None]:
    """Project every RuleTrace's char_span onto the phoneme axis.

    Later traces win for overlapping ranges (matches g2pk2's "last rule
    applied is the most recent surface change" intuition). Phonemes not
    covered by any trace stay None.
    """
    out: list[PhonologicalProcess | None] = [None] * n_phonemes
    for trace in rule_traces:
        # Forward map RuleTrace.rule_id (which holds PhonologicalProcess.value)
        # to the enum.
        try:
            proc = PhonologicalProcess(trace.rule_id)
        except ValueError:
            continue
        cs, ce = trace.char_span
        if cs >= ce or cs >= len(char_to_phon):
            continue
        ce = min(ce, len(char_to_phon))
        phon_s = char_to_phon[cs][0]
        phon_e = char_to_phon[ce - 1][1]
        for pi in range(phon_s, min(phon_e, n_phonemes)):
            out[pi] = proc
    return out


def _phoneme_index_to_syllable_index(pronunciation: str) -> list[int]:
    """For each canonical phoneme index, the 0-based Hangul syllable it belongs to.

    Used by feedback to render highlight spans and choose example words.
    Non-Hangul characters don't contribute phonemes and don't advance the
    syllable counter.
    """
    char_to_phon = _build_char_to_phoneme_ranges(pronunciation)
    if not char_to_phon:
        return []
    total_phons = char_to_phon[-1][1] if char_to_phon else 0
    out = [0] * total_phons
    syl_idx = 0
    for ch, (s, e) in zip(pronunciation, char_to_phon, strict=True):
        if e == s:
            continue
        for pi in range(s, e):
            out[pi] = syl_idx
        cp = ord(ch)
        if 0xAC00 <= cp <= 0xD7A3:
            syl_idx += 1
    return out


def _phoneme_index_to_syllable_position(pronunciation: str) -> list[SyllablePosition]:
    """For each canonical phoneme index, label it onset / nucleus / coda.

    Walks the NFD decomposition: initial ㅇ contributes no phoneme, so a
    bare CV syllable yields ['onset', 'nucleus'] of length 2 even though
    the source had three NFD codepoints. CVC syllables yield three.
    """
    nfd = unicodedata.normalize("NFD", pronunciation)
    out: list[SyllablePosition] = []
    nfd_idx = 0
    for ch in pronunciation:
        cp = ord(ch)
        if not (0xAC00 <= cp <= 0xD7A3):
            # Non-Hangul: NFD char usually decomposes to itself; skip.
            if nfd_idx < len(nfd) and nfd[nfd_idx] == ch:
                nfd_idx += 1
            continue
        n_jamo = 3 if (cp - 0xAC00) % 28 != 0 else 2
        for slot in range(n_jamo):
            if nfd_idx >= len(nfd):
                break
            jc = nfd[nfd_idx]
            jcp = ord(jc)
            nfd_idx += 1
            if 0x1100 <= jcp <= 0x1112:
                if jc != "ᄋ":
                    out.append("onset")
            elif 0x1161 <= jcp <= 0x1175:
                out.append("nucleus")
            elif 0x11A8 <= jcp <= 0x11C2:
                out.append("coda")
            _ = slot  # silence unused-loop-var
    return out


# Suppress unused-import lint: NASALS / VOWELS exported for downstream
# consumers (feedback module's L1 matchers); referenced via module attr.
_ = (NASALS, VOWELS, CONSONANTS)


__all__ = [
    "DEFAULT_CONFIDENCE_HIGH_POST",
    "DEFAULT_CONFIDENCE_LOW_POST",
    "DEFAULT_CONFIDENCE_VERY_LOW_POST",
    "DEFAULT_DISTORTION_SCORE",
    "DEFAULT_MAX_LOW_CONFIDENCE_PER_UTT",
    "DEFAULT_MAX_VERY_LOW_CONFIDENCE_PER_UTT",
    "DiagnosedError",
    "UtteranceDiagnosis",
    "classify_confidence_band",
    "diagnose_utterance",
    "to_scoring_result",
]


# --- ScoringResult adapter (WS0 contract; WS1 implementation) ----------------


# Label vocabulary for ``GopScore.label`` — kept narrow on purpose so FE
# can branch on the exact string. Anything not in this set is a contract
# violation and downstream consumers should refuse to render.
_GOP_LABEL_CORRECT = "correct"
_GOP_LABEL_MISPRONOUNCED = "mispronounced"
_GOP_LABEL_MISSING = "missing"
_GOP_LABEL_DISTORTED = "distortion"

_ERR_FORM_TO_GOP_LABEL: dict[ErrorForm, str] = {
    ErrorForm.SUBSTITUTION: _GOP_LABEL_MISPRONOUNCED,
    ErrorForm.OMISSION: _GOP_LABEL_MISSING,
    ErrorForm.INSERTION: _GOP_LABEL_MISPRONOUNCED,
    ErrorForm.DISTORTION: _GOP_LABEL_DISTORTED,
}


def _normalize_to_unit(log_prob: float | None) -> float:
    """Project a (−∞, 0] log-prob onto [0, 1] via ``exp``.

    Forced-align span scores are mean log-probabilities (closer to 0 is
    better). ``exp(score)`` is the geometric-mean probability — a clean
    normalization with no extra parameters. Missing scores produce 0.0
    (the conservative choice; a phoneme we couldn't measure is treated
    as worst-case rather than best-case for GOP).
    """
    if log_prob is None:
        return 0.0
    # Clamp insane scores to avoid math.exp overflow on synthetic inputs.
    if log_prob >= 0.0:
        return 1.0
    if log_prob < -50.0:  # exp(-50) ≈ 1.9e-22, effectively zero
        return 0.0
    return math.exp(log_prob)


def to_scoring_result(diagnosis: UtteranceDiagnosis) -> ScoringResult:
    """Project an internal :class:`UtteranceDiagnosis` onto the wire-shape
    :class:`bareun_common.schemas.ScoringResult`.

    Contract:

    * ``gop_scores`` — one ``GopScore`` per canonical phoneme appearing in
      the alignment, ordered by ``canon_idx``. Insertions don't have a
      canonical anchor so they're omitted here (they still surface in the
      ``errors`` stream below). Labels are derived from the matching
      ``DiagnosedError`` when present, else ``"correct"``. ``score`` is the
      normalized geometric-mean probability of the canonical token across
      its forced-aligned span when available, falling back to the realized
      posterior, and finally to 0.0 when neither was measured.
    * ``errors`` — ``PronErrorEvent`` stream constructed from each surviving
      :class:`DiagnosedError`. Event ``type`` mirrors ``alignment_to_events``
      naming so consumers can union with the raw event stream produced
      during diagnosis.
    * ``timestamps`` — realized-side phoneme timestamps reconstructed from
      the alignment ops paired with the diagnosed errors. When the caller
      needs the full timestamp list they should keep using ``UtteranceDiagnosis``
      directly; this is best-effort for ScoringResult consumers.

    When the utterance was guard-rejected (``skipped_reason`` set) we
    return an empty ``ScoringResult`` rather than synthesizing speculative
    scores — the wire contract treats an empty payload as "no diagnosis"
    and callers should branch on that.
    """
    if diagnosis.skipped_reason is not None:
        return ScoringResult(gop_scores=[], errors=[], timestamps=[])

    # Index DiagnosedError by canon_idx for O(1) lookup when walking ops.
    err_by_canon: dict[int, DiagnosedError] = {}
    inserts: list[DiagnosedError] = []
    for err in diagnosis.errors:
        if err.op.canon_idx is not None:
            err_by_canon[err.op.canon_idx] = err
        else:
            inserts.append(err)

    gop_scores: list[GopScore] = []
    seen_canon: set[int] = set()
    for op in diagnosis.alignment:
        if op.canon_idx is None or op.canon is None:
            continue  # insertion — handled in errors only
        if op.canon_idx in seen_canon:
            continue  # defensive: alignment shouldn't duplicate canon idx
        seen_canon.add(op.canon_idx)

        err = err_by_canon.get(op.canon_idx)
        if err is None:
            # Either op == "equal" survived without DISTORTION, or the
            # error was suppressed by the confidence/GOP gate. Both count
            # as "correct" from the gop_scores wire perspective — the
            # learner did not produce a categorical error here.
            label = _GOP_LABEL_CORRECT
            # No DiagnosedError; we don't have a forced-align score plumbed
            # through here, so fall back to 1.0 to signal "no objection".
            score = 1.0
        elif err.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION:
            # Track-W: equal op flagged as low-confidence. From the wire-shape
            # perspective the learner did *not* produce a categorical error
            # (no substitution / omission / insertion / distortion edit), so
            # gop_scores stays "correct" and ``score`` reflects the actual
            # posterior so FE can render a softer band visually.
            label = _GOP_LABEL_CORRECT
            score = (
                max(0.0, min(1.0, err.asr_posterior))
                if err.asr_posterior is not None
                else 0.0
            )
        else:
            form = err.tags.error_form
            label = _ERR_FORM_TO_GOP_LABEL.get(form, _GOP_LABEL_MISPRONOUNCED) if form else _GOP_LABEL_MISPRONOUNCED
            # Prefer forced-align span score (acoustic), else realized
            # posterior (decode confidence), else 0.0.
            if err.forced_align_score is not None:
                score = _normalize_to_unit(err.forced_align_score)
            elif err.asr_posterior is not None:
                score = max(0.0, min(1.0, err.asr_posterior))
            else:
                score = 0.0

        gop_scores.append(GopScore(phoneme=op.canon, score=score, label=label))

    # Convert each DiagnosedError into a PronErrorEvent. ``diagnosis.events``
    # was filtered to surviving ops only; here we mirror that 1:1 against
    # the (post-gate) error list so the wire shape matches what diagnose()
    # consumers see in ``UtteranceDiagnosis.events``.
    pron_errors: list[PronErrorEvent] = []
    timestamps: list[PhonemeTimestamp] = []
    for ev in diagnosis.events:
        pron_errors.append(ev)
        # ev.time is (start, end); rebuild a synthetic PhonemeTimestamp
        # anchored on the realized phoneme when we have one.
        if ev.realized is not None:
            timestamps.append(
                PhonemeTimestamp(
                    phoneme=ev.realized, start=ev.time[0], end=ev.time[1]
                )
            )

    return ScoringResult(
        gop_scores=gop_scores, errors=pron_errors, timestamps=timestamps
    )

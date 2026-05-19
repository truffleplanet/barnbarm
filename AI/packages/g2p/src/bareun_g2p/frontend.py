"""Korean grapheme-to-phoneme conversion (g2pk2 + jamo decomposition).

This module owns the actual G2P work for the monorepo. Other packages
that need 한글→발음형 / jamo decomposition import from here:

- ``bareun_tts.g2p_frontend`` re-exports these for TTS input prep and
  keeps the TTS-specific ``prepare_input`` (which switches on
  ``InputMode``) close to the TTS code.
- The serving demo (``AI/scripts/ai_demo_server.py``) calls
  :func:`to_g2p_result` to produce a :class:`G2PResult` payload for the
  frontend card.

g2pk2 (the maintained fork of g2pK) is loaded lazily so callers that
only need ``pronunciation_to_jamo`` don't pay the import + mecab
dictionary load cost.

Rule traces are extracted via :mod:`bareun_g2p.engine`, which monkey-
patches g2pk2's internal ``gloss`` reporter. The patches install on
first call to a function that needs them, so callers that just want the
surface form (``g2pk_pronunciation``) still pay nothing extra.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

from bareun_common.logging_util import get_logger
from bareun_common.schemas import G2PResult, RuleTrace
from bareun_common.taxonomy import PhonologicalProcess

logger = get_logger(__name__)

# Result-level LRU cache size. Same input_text → same G2PResult; learners
# replay the same prompts often enough that even a small cache (default
# 256 entries ≈ a few hundred KB) covers ~the entire prompt bank. Override
# via env for benchmarking; 0 disables the cache entirely (callers fall
# back to ``to_g2p_result``).
_G2P_CACHE_SIZE = int(os.getenv("BAREUN_G2P_CACHE_SIZE", "256"))

_MORPH_TAG_RE = re.compile(r"/[EJPB]")

_HANGUL_START = 0xAC00
_HANGUL_END = 0xD7A3

_CHOSEONG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"  # 19
_JUNGSEONG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"  # 21
_JONGSEONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"  # 28; index 0 = no final

_g2pk_instance = None


def _g2pk():
    global _g2pk_instance
    if _g2pk_instance is None:
        try:
            from g2pk2 import G2p

            from bareun_g2p.engine import install_patches
        except ImportError as e:  # pragma: no cover — exercised at runtime
            logger.error(
                "g2pk2 init failed — missing dependency",
                exc_info=True,
                extra={
                    "missing_package": "g2pk2",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "g2pk2 is required for g2p_pron/jamo conversion. "
                "Install with: uv sync --extra ai-demo  (or bareun-g2p[frontend])"
            ) from e
        # Patches must be installed before G2p() is constructed — the
        # constructor calls get_rule_id2text() and caches the dict on
        # self.rule2text. Idempotent.
        install_patches()
        _g2pk_instance = G2p()
        logger.info("g2pk2 initialized")
    return _g2pk_instance


def _decompose_syllable(char: str) -> str:
    """Turn a precomposed Hangul syllable into its compatibility-jamo pieces.

    Non-Hangul characters pass through unchanged. Used only as a building
    block for :func:`pronunciation_to_jamo`.
    """
    code = ord(char)
    if not (_HANGUL_START <= code <= _HANGUL_END):
        return char
    index = code - _HANGUL_START
    cho = index // (21 * 28)
    jung = (index % (21 * 28)) // 28
    jong = index % 28
    pieces = _CHOSEONG[cho] + _JUNGSEONG[jung]
    if jong != 0:
        pieces += _JONGSEONG[jong]
    return pieces


def pronunciation_to_jamo(pronunciation: str) -> str:
    """Decompose a 한글 surface string into space-separated syllable jamo groups.

    '국민' → 'ㄱㅜㄱ ㅁㅣㄴ'; '궁민' → 'ㄱㅜㅇ ㅁㅣㄴ'.

    Non-Hangul characters are preserved verbatim and join the surrounding
    syllable boundary by existing whitespace only. Spaces in the input act
    as explicit syllable-group separators.
    """
    groups: list[str] = []
    buf: list[str] = []
    for ch in pronunciation:
        if ch.isspace():
            if buf:
                groups.append("".join(buf))
                buf = []
            continue
        code = ord(ch)
        if _HANGUL_START <= code <= _HANGUL_END:
            # Each Hangul syllable becomes its own space-separated group.
            if buf:
                groups.append("".join(buf))
                buf = []
            groups.append(_decompose_syllable(ch))
        else:
            buf.append(ch)
    if buf:
        groups.append("".join(buf))
    return " ".join(groups)


def g2pk_pronunciation(text: str) -> str:
    """Run g2pk2 on ``text`` and return its 한글 surface output."""
    return _g2pk()(text)


def g2pk_phoneme_seq(text: str) -> str:
    """Return g2pk2's 발음형 decomposed into compatibility jamo."""
    return pronunciation_to_jamo(g2pk_pronunciation(text))


def reset_g2pk_cache() -> None:
    """Clear the cached g2pk2 instance. Useful between tests or after config changes."""
    global _g2pk_instance
    _g2pk_instance = None


def _diff_char_span(before: str, after: str) -> tuple[int, int]:
    """Coarse char-range hint for which characters this step rewrote.

    Strips morphological tags (/E /J /P /B) g2pk2 leaves embedded, then
    finds the first and last differing characters. Returns ``(0, 0)``
    when the strings are equal post-strip (a noop step we shouldn't
    have collected, but be robust).

    Returned span is on the ``before`` side. For most Korean phonological
    rewrites the syllable count is preserved, so this span also lines up
    with the original ``text`` — but composite steps that change syllable
    boundaries (very rare) may be off by one. v2 should track jamo→char
    indices through the pipeline for exact spans.
    """
    b = _MORPH_TAG_RE.sub("", before)
    a = _MORPH_TAG_RE.sub("", after)
    if b == a:
        return (0, 0)
    n = min(len(b), len(a))
    start = 0
    while start < n and b[start] == a[start]:
        start += 1
    eb = len(b)
    ea = len(a)
    while eb > start and ea > start and b[eb - 1] == a[ea - 1]:
        eb -= 1
        ea -= 1
    return (start, eb)


def _trace_step_to_rule_traces(step) -> list[RuleTrace]:
    """Convert one g2pk2 :class:`TraceStep` to one-or-more :class:`RuleTrace`.

    A step may map to N processes (table.csv composites) or 0 (rules
    g2pk2 emits but our 14-process taxonomy doesn't cover, e.g. 5항).
    Untagged steps are dropped so consumers see only diagnosable rules.
    """
    from bareun_g2p.taxonomy_map import map_rule_ids

    processes = map_rule_ids(step.rule_ids)
    if not processes:
        return []
    span = _diff_char_span(step.before, step.after)
    before_clean = _MORPH_TAG_RE.sub("", step.before)
    after_clean = _MORPH_TAG_RE.sub("", step.after)
    return [
        RuleTrace(
            rule_id=proc.value,
            name=_PROCESS_KO_NAME.get(proc, proc.value),
            before=before_clean,
            after=after_clean,
            char_span=span,
        )
        for proc in processes
    ]


# Korean labels for the 14 processes — used in RuleTrace.name so UI/feedback
# can render "비음화" instead of "NASALIZATION". Keep in sync with
# bareun_common.taxonomy.PhonologicalProcess.
_PROCESS_KO_NAME: dict[PhonologicalProcess, str] = {
    PhonologicalProcess.CODA_NEUTRALIZATION: "음절끝소리 중화",
    PhonologicalProcess.NASALIZATION: "비음화",
    PhonologicalProcess.LATERALIZATION: "유음화",
    PhonologicalProcess.PALATALIZATION: "구개음화",
    PhonologicalProcess.ASPIRATION: "격음화",
    PhonologicalProcess.TENSIFICATION_OBSTRUENT: "경음화 (장애음 뒤)",
    PhonologicalProcess.TENSIFICATION_NASAL_STEM: "경음화 (용언 어간말)",
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L: "경음화 (한자어 ㄹ)",
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L: "경음화 (관형사형 -ㄹ)",
    PhonologicalProcess.TENSIFICATION_COMPOUND: "경음화 (사이시옷)",
    PhonologicalProcess.H_DELETION: "ㅎ 탈락",
    PhonologicalProcess.RESYLLABIFICATION: "연음",
    PhonologicalProcess.CLUSTER_SIMPLIFICATION: "겹받침 단순화",
    PhonologicalProcess.N_INSERTION: "ㄴ 첨가",
}


def to_g2p_result(text: str) -> G2PResult:
    """Build a :class:`G2PResult` for ``text`` — the demo + serving payload.

    Runs g2pk2 inside the trace context so each phonological rewrite
    g2pk2 performs becomes a :class:`RuleTrace` entry. Steps whose
    rule_ids don't map to any of the 14 processes in our taxonomy
    (mostly 5항 모음 변동 / 16항 자모 명칭) are dropped — they're
    diagnostically uninteresting.
    """
    from bareun_g2p.engine import trace_g2p

    g2p = _g2pk()
    pronunciation, steps = trace_g2p(g2p, text)
    phoneme_seq = pronunciation_to_jamo(pronunciation)
    rule_traces: list[RuleTrace] = []
    for step in steps:
        rule_traces.extend(_trace_step_to_rule_traces(step))
    return G2PResult(
        text=text,
        pronunciation=pronunciation,
        phoneme_seq=phoneme_seq,
        rule_traces=rule_traces,
    )


# Result-level memoization. Same text → same G2PResult, full stop —
# G2PResult is a frozen Pydantic model and downstream consumers treat
# it as immutable. Using ``lru_cache`` keeps it process-local (matches
# the model-per-worker process model the rest of the pipeline assumes)
# and gives us a hit-rate dashboard knob via ``cache_info()``.
#
# Why a separate function instead of decorating ``to_g2p_result``:
# unit tests + the trace_g2p ContextVar both expect cache-free behaviour
# on every call, and some downstream uses (e.g. native fp audits that
# vary on prompt micro-text) prefer no caching. Callers in the hot
# serving path opt in explicitly via ``to_g2p_result_cached``.
@lru_cache(maxsize=_G2P_CACHE_SIZE if _G2P_CACHE_SIZE > 0 else None)
def _to_g2p_result_cached_impl(text: str) -> G2PResult:
    return to_g2p_result(text)


def to_g2p_result_cached(text: str) -> G2PResult:
    """LRU-cached wrapper around :func:`to_g2p_result`.

    Cache key is the raw input text. Repeated invocations for the same
    prompt (the common case for learners replaying example sentences)
    skip the g2pk2 + mecab + table-walk cost entirely — the result hits
    a Python dict and returns in microseconds.

    Cache size is process-local and tunable via the
    ``BAREUN_G2P_CACHE_SIZE`` env var (default 256). Set to 0 to disable
    caching entirely (this wrapper then becomes a passthrough).
    """
    if _G2P_CACHE_SIZE == 0:
        return to_g2p_result(text)
    return _to_g2p_result_cached_impl(text)


def g2p_cache_info():
    """Expose ``functools.lru_cache.cache_info()`` for observability.

    Returns ``None`` when caching is disabled. Callers (e.g. /metrics
    handlers) can read ``info.hits`` / ``info.misses`` to plot a hit
    rate without reaching into private state.
    """
    if _G2P_CACHE_SIZE == 0:
        return None
    return _to_g2p_result_cached_impl.cache_info()


def reset_g2p_result_cache() -> None:
    """Clear the cached G2PResults. Useful in tests and after model
    reloads where canonical sequences may have shifted.
    """
    if _G2P_CACHE_SIZE > 0:
        _to_g2p_result_cached_impl.cache_clear()


__all__ = [
    "g2p_cache_info",
    "g2pk_phoneme_seq",
    "g2pk_pronunciation",
    "pronunciation_to_jamo",
    "reset_g2p_result_cache",
    "reset_g2pk_cache",
    "to_g2p_result",
    "to_g2p_result_cached",
]

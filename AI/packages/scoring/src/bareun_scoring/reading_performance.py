"""Reading-performance gate (Part 0 of the diagnosis taxonomy).

Distinguishes utterances where the learner failed to produce the target
sequence at all (filler, restart, mumble, lexical insert/omit/swap) from
utterances we should pass on to phoneme-level diagnosis.

Why it matters: a learner who reads "이... 안녕하세요" with a filler at
the start should not be told their pronunciation is wrong — the right
feedback is "다시 한번 읽어볼까요?". Running phoneme diagnosis against
mis-aligned audio produces fake L1 signature matches.

The detector is fed external word-level results (faster-whisper +
optional Silero VAD): scoring deliberately doesn't depend on the heavy
Whisper stack. Callers who don't have these inputs simply skip this
gate.
"""

from __future__ import annotations

from dataclasses import dataclass

from bareun_common.taxonomy import ReadingPerformanceError

# Korean non-lexical fillers. Conservative list — common spoken-but-not-
# written hesitations. Variants like "어어", "그그" are caught by checking
# for repetition of any single member in the realized stream.
NON_LEXICAL_WORDS: frozenset[str] = frozenset({
    "어", "음", "그", "이", "저", "에", "흠", "아",
    "어어", "음음", "그그",
})  # fmt: skip

# faster-whisper avg_logprob below this — model wasn't confident in any
# of the words it emitted. Empirically Whisper-large-v3 KO clusters
# clean speech ≥ -0.4 and degrades to ~-1.0 on mumble. Threshold conservative.
DEFAULT_MUMBLE_LOGPROB: float = -0.7

# Character-level edit-distance ratio above which we declare the learner
# said something substantially different. Char-level (whitespace stripped)
# is more robust than word-level because Whisper KO splits Hangul
# whitespace inconsistently — sometimes per 어절, sometimes per syllable.
# Native audit at 0.30 was too aggressive (long utterances naturally drift
# 10-20% even when readback is fine); 0.40 captures real lexical swaps.
DEFAULT_LEX_SWAP_RATE: float = 0.40


@dataclass(frozen=True)
class WordEmission:
    """One word from a word-level transcription (faster-whisper compatible).

    ``avg_logprob`` is the per-word log-probability, not the whole
    segment's. For faster-whisper, segments expose ``words`` with this
    field; pass each through verbatim.
    """

    word: str
    start: float
    end: float
    avg_logprob: float


@dataclass(frozen=True)
class ReadingPerformanceResult:
    """Output of the gate.

    ``kind=None`` means the utterance is a valid attempt and should be
    forwarded to phoneme-level diagnosis. Otherwise the caller surfaces
    a re-read message and stops.
    """

    kind: ReadingPerformanceError | None
    detail: str = ""


def detect_reading_performance(
    *,
    canonical_text: str,
    word_emissions: list[WordEmission],
    audio_duration: float | None = None,
    mumble_logprob: float = DEFAULT_MUMBLE_LOGPROB,
    lex_swap_rate: float = DEFAULT_LEX_SWAP_RATE,
) -> ReadingPerformanceResult:
    """Decide whether ``word_emissions`` represents a valid attempt.

    Order is from most-decisive to least-decisive — the first hit wins,
    so MUMBLING (acoustic failure) preempts content-based classes.
    """
    realized = [w.word.strip() for w in word_emissions if w.word.strip()]

    # 1) MUMBLING — model emitted very little or with low confidence.
    if not realized:
        if audio_duration is not None and audio_duration > 0.5:
            return ReadingPerformanceResult(
                kind=ReadingPerformanceError.MUMBLING,
                detail=f"no words detected in {audio_duration:.1f}s of audio",
            )
        # No audio, no words — treat as valid (empty submission).
        return ReadingPerformanceResult(kind=None)

    avg_lp = sum(w.avg_logprob for w in word_emissions) / len(word_emissions)
    if avg_lp < mumble_logprob:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.MUMBLING,
            detail=f"avg word logprob {avg_lp:.2f} below threshold {mumble_logprob:.2f}",
        )

    # 2) Tokenize canonical to whitespace-separated 어절 units. Korean
    #    whitespace tokenization is rough but matches how learners
    #    "chunk" reading; finer morphological splits aren't needed here.
    canonical = canonical_text.split()
    if not canonical:
        return ReadingPerformanceResult(kind=None)

    # 3) RESTART — same word emitted twice within a short gap, where
    #    the first instance also matches a canonical word. Catches "안...
    #    안녕하세요" but not normal repetition of an actual canonical word.
    restart_match = _find_restart(realized, word_emissions, canonical)
    if restart_match is not None:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.RESTART,
            detail=f"repeated start word {restart_match!r}",
        )

    # 4) FILLER — non-lexical interjection that isn't in canonical.
    filler_word = _find_filler(realized, canonical)
    if filler_word is not None:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.FILLER,
            detail=f"non-lexical word {filler_word!r} not in canonical",
        )

    # 5) Character-level edit distance (whitespace stripped). Word-level
    #    boundaries from Whisper KO aren't reliable enough to trust per-
    #    어절; collapse to char strings on both sides and let the rate
    #    speak. Length-aware: short canonical (<10 chars) needs ≥3 char
    #    diffs to fire — single-syllable noise shouldn't trigger a re-read.
    canonical_chars = "".join(canonical)
    realized_chars = "".join(realized)
    n_chars = len(canonical_chars)
    if n_chars == 0:
        return ReadingPerformanceResult(kind=None)
    char_edits = _levenshtein(canonical_chars, realized_chars)
    char_edit_rate = char_edits / n_chars

    # 5a) Length asymmetry first — when realized is much shorter or
    #     longer than canonical, the dominant story is omission/insertion
    #     even if the edit rate would otherwise read as a "substitution".
    len_ratio = len(realized_chars) / n_chars
    if char_edits >= 3 and len_ratio < 0.6:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.OMISSION_LEXICAL,
            detail=f"realized {len(realized_chars)} chars vs canonical {n_chars} chars",
        )
    if char_edits >= 3 and len_ratio > 1.5:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.INSERTION_LEXICAL,
            detail=f"realized {len(realized_chars)} chars vs canonical {n_chars} chars",
        )

    # 5b) Comparable length but high edit rate → mostly different utterance.
    #     Char-level diff ≥40% (configurable) and ≥3 absolute character
    #     changes.
    if char_edit_rate > lex_swap_rate and char_edits >= 3:
        return ReadingPerformanceResult(
            kind=ReadingPerformanceError.SUBSTITUTION_LEXICAL,
            detail=f"char-level edit rate {char_edit_rate:.0%} ({char_edits}/{n_chars} chars)",
        )

    # 6) Nothing tripped — looks like a valid attempt.
    return ReadingPerformanceResult(kind=None)


# --- helpers ----------------------------------------------------------------


def _find_filler(realized: list[str], canonical: list[str]) -> str | None:
    """Return the first non-lexical word found in realized but not in canonical."""
    canon_set = set(canonical)
    for w in realized:
        if w in NON_LEXICAL_WORDS and w not in canon_set:
            return w
    return None


def _find_restart(
    realized: list[str],
    word_emissions: list[WordEmission],
    canonical: list[str],
) -> str | None:
    """Detect "X... X..." pattern early in the utterance.

    Restricts to the leading 3 emissions with a small inter-word gap;
    repetition further into the utterance is more likely natural
    emphasis or planned repetition.
    """
    if len(word_emissions) < 2:
        return None
    canon_set = set(canonical)
    for i in range(min(2, len(word_emissions) - 1)):
        a, b = word_emissions[i], word_emissions[i + 1]
        if a.word == b.word and a.word in canon_set:
            return a.word
    return None


def _levenshtein(a: str, b: str) -> int:
    """Standard Levenshtein distance over character sequences. Used at
    char granularity so Whisper KO's inconsistent whitespace splitting
    can't trip the gate on length-mismatch artifacts.
    """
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


def _word_alignment_counts(canonical: list[str], realized: list[str]) -> tuple[int, int, int]:
    """Standard Levenshtein op counts at word granularity (ins, del, sub)."""
    if not canonical and not realized:
        return (0, 0, 0)
    if not canonical:
        return (len(realized), 0, 0)
    if not realized:
        return (0, len(canonical), 0)

    # Compact DP — we only need final counts, not the full backtrace.
    m, n = len(canonical), len(realized)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    op = [[("e", 0, 0, 0)] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
        op[i][0] = ("d", 0, i, 0)
    for j in range(n + 1):
        dp[0][j] = j
        op[0][j] = ("i", j, 0, 0)
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if canonical[i - 1] == realized[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
                op[i][j] = ("e", op[i - 1][j - 1][1], op[i - 1][j - 1][2], op[i - 1][j - 1][3])
            else:
                # Pick min of substitute / delete / insert.
                cand_sub = dp[i - 1][j - 1] + 1
                cand_del = dp[i - 1][j] + 1
                cand_ins = dp[i][j - 1] + 1
                best = min(cand_sub, cand_del, cand_ins)
                dp[i][j] = best
                if best == cand_sub:
                    prev = op[i - 1][j - 1]
                    op[i][j] = (prev[0], prev[1], prev[2], prev[3] + 1)
                elif best == cand_del:
                    prev = op[i - 1][j]
                    op[i][j] = (prev[0], prev[1], prev[2] + 1, prev[3])
                else:
                    prev = op[i][j - 1]
                    op[i][j] = (prev[0], prev[1] + 1, prev[2], prev[3])
    _, ins, dels, subs = op[m][n]
    return ins, dels, subs


__all__ = [
    "DEFAULT_LEX_SWAP_RATE",
    "DEFAULT_MUMBLE_LOGPROB",
    "NON_LEXICAL_WORDS",
    "ReadingPerformanceResult",
    "WordEmission",
    "detect_reading_performance",
]

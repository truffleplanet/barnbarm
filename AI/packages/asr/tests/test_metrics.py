"""Tests for bareun_asr.metrics."""

from __future__ import annotations

import numpy as np
import pytest

from bareun_asr.metrics import (
    EvalRecord,
    confusion_matrix,
    ctc_greedy_decode,
    ctc_greedy_decode_with_frames,
    ids_to_phoneme_str,
    per,
    per_by_group,
    per_phoneme_stats,
    speaker_per_distribution,
    summarize,
)

# Toy 5-token vocab: blank=0, |=1, then three "phonemes" aa/bb/cc.
VOCAB = {"<pad>": 0, "|": 1, "aa": 2, "bb": 3, "cc": 4}
ID2TOK = {i: t for t, i in VOCAB.items()}
BLANK = 0


# ─── ctc_greedy_decode ────────────────────────────────────────────────────


def test_ctc_collapses_repeats_and_drops_blanks():
    out = ctc_greedy_decode([[2, 2, 0, 3, 3, 3, 0, 4]], blank_id=BLANK)
    assert out == [[2, 3, 4]]


def test_ctc_keeps_intentional_repeat_separated_by_blank():
    # "aa | aa" — blank between two same tokens means two emissions, not one.
    out = ctc_greedy_decode([[2, 0, 2]], blank_id=BLANK)
    assert out == [[2, 2]]


def test_ctc_treats_negative_pad_as_blank():
    # HF Trainer pads predictions across batches with -100.
    out = ctc_greedy_decode([[2, -100, -100, 3]], blank_id=BLANK)
    assert out == [[2, 3]]


def test_ctc_all_blank_yields_empty():
    out = ctc_greedy_decode([[0, 0, 0]], blank_id=BLANK)
    assert out == [[]]


def test_ctc_handles_numpy_input():
    arr = np.array([[2, 2, 0, 3]])
    assert ctc_greedy_decode(arr, blank_id=BLANK) == [[2, 3]]


# ─── ctc_greedy_decode_with_frames ────────────────────────────────────────


def test_ctc_with_frames_collapses_and_records_first_emission():
    # frame    : 0  1  2  3  4  5  6  7
    # token id : 2  2  0  3  3  3  0  4
    # expected : decoded ids [2, 3, 4]; emitted at frames [0, 3, 7].
    out = ctc_greedy_decode_with_frames([[2, 2, 0, 3, 3, 3, 0, 4]], blank_id=BLANK)
    assert out == [([2, 3, 4], [0, 3, 7])]


def test_ctc_with_frames_blank_separated_repeat_emits_twice():
    # frame    : 0 1 2
    # token id : 2 0 2  →  decoded [2, 2] at frames [0, 2]
    out = ctc_greedy_decode_with_frames([[2, 0, 2]], blank_id=BLANK)
    assert out == [([2, 2], [0, 2])]


def test_ctc_with_frames_treats_negative_as_blank():
    out = ctc_greedy_decode_with_frames([[2, -100, -100, 3]], blank_id=BLANK)
    assert out == [([2, 3], [0, 3])]


def test_ctc_with_frames_all_blank_yields_empty():
    out = ctc_greedy_decode_with_frames([[0, 0, 0]], blank_id=BLANK)
    assert out == [([], [])]


def test_ctc_with_frames_handles_batch():
    out = ctc_greedy_decode_with_frames([[2, 2, 3], [0, 4, 4]], blank_id=BLANK)
    assert out == [([2, 3], [0, 2]), ([4], [1])]


# ─── ids_to_phoneme_str ───────────────────────────────────────────────────


def test_ids_to_phoneme_str_filters_specials():
    # | is a special token (word delimiter), not a phoneme.
    assert ids_to_phoneme_str([2, 1, 3, 4], ID2TOK) == "aa bb cc"


def test_ids_to_phoneme_str_empty_in_empty_out():
    assert ids_to_phoneme_str([], ID2TOK) == ""


# ─── per (overall) ────────────────────────────────────────────────────────


def test_per_perfect_is_zero():
    assert per(["aa bb cc"], ["aa bb cc"]) == 0.0


def test_per_completely_wrong_is_one():
    # Every position substituted with a non-overlapping token → 100% error.
    # (Cyclic rotations like "aa bb cc"→"bb cc aa" don't qualify — jiwer's
    # optimal alignment turns those into del + keeps + ins, which is < 1.0.)
    assert per(["aa aa aa"], ["bb bb bb"]) == pytest.approx(1.0)


def test_per_empty_hyp_is_one():
    # Empty hyp → all reference phonemes are deletions → PER=1.
    # _safe_pair substitutes "<empty>" so jiwer still computes 1.0
    # (3 deletions / 3 ref = 1.0 if the sentinel is also wrong).
    assert per(["aa bb cc"], [""]) == pytest.approx(1.0)


def test_per_empty_input_returns_zero():
    assert per([], []) == 0.0


# ─── per_by_group ─────────────────────────────────────────────────────────


def _rec(rid, ref, hyp, source="seoul", speaker="s01", tier="unknown"):
    return EvalRecord(
        id=rid,
        ref_ids=tuple(VOCAB[t] for t in ref.split()),
        hyp_ids=tuple(VOCAB[t] for t in hyp.split()),
        source=source,
        speaker=speaker,
        tier=tier,
    )


def test_eval_record_tier_defaults_to_unknown():
    r = EvalRecord(id="x", ref_ids=(2,), hyp_ids=(2,), source="seoul", speaker="s01")
    assert r.tier == "unknown"


def test_per_by_group_splits_by_source():
    # Two seoul records (perfect), one zeroth (wrong).
    records = [
        _rec("a", "aa bb", "aa bb", source="seoul"),
        _rec("b", "cc",    "cc",    source="seoul"),
        _rec("c", "aa bb", "cc bb", source="zeroth_korean"),
    ]
    out = per_by_group(records, ID2TOK, "source")
    assert out["seoul"] == 0.0
    assert out["zeroth_korean"] == pytest.approx(0.5)  # 1 sub / 2 ref


def test_per_by_group_splits_by_speaker():
    records = [
        _rec("a", "aa bb", "aa bb", speaker="s01"),
        _rec("b", "aa bb", "cc bb", speaker="s02"),
    ]
    out = per_by_group(records, ID2TOK, "speaker")
    assert out["s01"] == 0.0
    assert out["s02"] == pytest.approx(0.5)


def test_per_by_group_splits_by_tier():
    records = [
        _rec("a", "aa bb", "aa bb", tier="clean"),
        _rec("b", "aa bb", "cc bb", tier="noisy"),
    ]
    out = per_by_group(records, ID2TOK, "tier")
    assert out["clean"] == 0.0
    assert out["noisy"] == pytest.approx(0.5)


def test_per_by_group_accepts_callable_key():
    # Composite source × tier label without subclassing EvalRecord.
    records = [
        _rec("a", "aa bb", "aa bb", source="seoul",         tier="clean"),
        _rec("b", "aa bb", "cc bb", source="seoul",         tier="noisy"),
        _rec("c", "aa bb", "aa bb", source="zeroth_korean", tier="clean"),
    ]
    out = per_by_group(records, ID2TOK, lambda r: f"{r.source}:{r.tier}")
    assert out["seoul:clean"] == 0.0
    assert out["seoul:noisy"] == pytest.approx(0.5)
    assert out["zeroth_korean:clean"] == 0.0


# ─── speaker_per_distribution ─────────────────────────────────────────────


def test_speaker_distribution_picks_worst_speaker():
    records = [
        _rec("a", "aa bb", "aa bb", speaker="good"),
        _rec("b", "aa bb", "cc cc", speaker="bad"),  # 2 sub / 2 ref = 1.0
    ]
    stats = speaker_per_distribution(records, ID2TOK)
    assert stats["speaker_per_mean"] == pytest.approx(0.5)
    worst = stats["speaker_per_worst5"]
    assert worst[0][0] == "bad"
    assert worst[0][1] == pytest.approx(1.0)


# ─── per_phoneme_stats ────────────────────────────────────────────────────


def test_per_phoneme_counts_substitutions_and_deletions():
    # ref: aa bb cc aa
    # hyp: aa bb        → cc deleted, second aa deleted
    records = [_rec("x", "aa bb cc aa", "aa bb")]
    stats = per_phoneme_stats(records, ID2TOK)
    assert stats["aa"]["count"] == 2
    assert stats["aa"]["del_rate"] == pytest.approx(0.5)  # 1 of 2 aa's deleted
    assert stats["bb"]["err_rate"] == 0.0
    assert stats["cc"]["del_rate"] == pytest.approx(1.0)


def test_per_phoneme_substitution_attributed_to_ref():
    # ref aa → hyp bb is a substitution against aa, not bb.
    records = [_rec("x", "aa", "bb")]
    stats = per_phoneme_stats(records, ID2TOK)
    assert stats["aa"]["sub_rate"] == pytest.approx(1.0)
    # bb shouldn't be in stats — it never appeared in any reference.
    assert "bb" not in stats


# ─── confusion_matrix ─────────────────────────────────────────────────────


def test_confusion_matrix_records_pair():
    records = [_rec("x", "aa bb cc", "aa cc cc")]  # bb→cc substitution
    conf = confusion_matrix(records, ID2TOK)
    assert conf == {("bb", "cc"): 1}


def test_confusion_matrix_ignores_correct_and_pure_deletions():
    records = [_rec("x", "aa bb", "aa")]  # bb deleted, no substitution
    assert confusion_matrix(records, ID2TOK) == {}


# ─── summarize ────────────────────────────────────────────────────────────


def test_summarize_returns_expected_keys():
    records = [
        _rec("a", "aa bb", "aa bb", source="seoul",         speaker="s01", tier="clean"),
        _rec("b", "aa bb", "cc bb", source="zeroth_korean", speaker="s02", tier="clean"),
    ]
    out = summarize(records, ID2TOK)
    assert set(out) >= {
        "per",
        "per_by_source",
        "per_by_tier",
        "per_by_source_tier",
        "speaker_per_mean",
        "speaker_per_p50",
        "speaker_per_p95",
        "speaker_per_worst5",
    }
    assert out["per_by_source"]["seoul"] == 0.0
    assert out["per_by_source"]["zeroth_korean"] == pytest.approx(0.5)


def test_summarize_stratifies_by_source_and_tier():
    # 4 utts, 3 source × tier buckets:
    #   seoul:clean → perfect (0.0)
    #   seoul:noisy → wrong   (1.0)
    #   zeroth_korean:clean → half wrong (0.5 from 1 sub / 2 ref)
    records = [
        _rec("a", "aa bb", "aa bb", source="seoul",         tier="clean"),
        _rec("b", "aa bb", "cc cc", source="seoul",         tier="noisy"),
        _rec("c", "aa bb", "aa bb", source="zeroth_korean", tier="clean"),
        _rec("d", "aa bb", "cc bb", source="zeroth_korean", tier="clean"),
    ]
    out = summarize(records, ID2TOK)
    assert out["per_by_tier"]["clean"] == pytest.approx(1.0 / 6.0)  # 1 sub / 6 ref tokens
    assert out["per_by_tier"]["noisy"] == pytest.approx(1.0)
    st = out["per_by_source_tier"]
    assert st["seoul:clean"] == 0.0
    assert st["seoul:noisy"] == pytest.approx(1.0)
    assert st["zeroth_korean:clean"] == pytest.approx(0.25)  # 1 sub / 4 ref

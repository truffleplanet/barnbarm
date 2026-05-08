"""Phoneme alignment unit tests."""

from __future__ import annotations

from bareun_scoring.alignment import align_phonemes


def test_identity_alignment():
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    real = ["k0", "uu", "ng", "mm", "uu", "ll"]
    ops = align_phonemes(canon, real)
    assert all(op.op == "equal" for op in ops)
    assert [op.canon for op in ops] == canon


def test_substitution_only():
    # ㄴ→ㄹ at position 2
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    real = ["k0", "uu", "nn", "mm", "uu", "ll"]
    ops = align_phonemes(canon, real)
    sub_ops = [op for op in ops if op.op == "substitute"]
    assert len(sub_ops) == 1
    assert sub_ops[0].canon == "ng"
    assert sub_ops[0].realized == "nn"


def test_deletion():
    canon = ["k0", "uu", "ll"]
    real = ["k0", "uu"]
    ops = align_phonemes(canon, real)
    del_ops = [op for op in ops if op.op == "delete"]
    assert len(del_ops) == 1
    assert del_ops[0].canon == "ll"
    assert del_ops[0].real_idx is None


def test_insertion():
    canon = ["k0", "ii", "mm", "ch", "ii"]
    # vowel epenthesis after coda
    real = ["k0", "ii", "mm", "uu", "ch", "ii"]
    ops = align_phonemes(canon, real)
    ins_ops = [op for op in ops if op.op == "insert"]
    assert len(ins_ops) == 1
    assert ins_ops[0].realized == "uu"
    assert ins_ops[0].canon_idx is None


def test_empty_realized_all_deletions():
    canon = ["k0", "uu", "ll"]
    real: list[str] = []
    ops = align_phonemes(canon, real)
    assert [op.op for op in ops] == ["delete"] * 3


def test_both_empty():
    assert align_phonemes([], []) == []

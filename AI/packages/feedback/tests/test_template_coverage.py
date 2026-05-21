"""Template-side coverage guards.

Complements ``test_l1_coverage.py`` by enforcing the *template* side of
``docs/taxonomy/scoring-coverage-matrix.md``:

* every :class:`PhonologicalProcess` has a Korean message and a drill;
* every reachable (Domain, Form) combination has a generic fallback for
  the DISTORTION form (newly enabled);
* template format strings only reference the documented slots so the
  builder's ``.format(...)`` call can't raise at runtime.
"""

from __future__ import annotations

import string

import pytest
from bareun_common.taxonomy import (
    ErrorDomain,
    ErrorForm,
    PhonologicalProcess,
)
from bareun_feedback.templates import (
    DRILL_BANK,
    GENERIC_MESSAGES,
    L1_MESSAGES,
    PROCESS_MESSAGES,
)

ALLOWED_SLOTS = {"canonical", "realized", "syllable"}


@pytest.mark.parametrize(
    "process",
    list(PhonologicalProcess),
    ids=lambda p: p.value,
)
def test_every_process_has_message(process):
    assert process in PROCESS_MESSAGES, (
        f"PROCESS_MESSAGES missing entry for {process.value}"
    )


@pytest.mark.parametrize(
    "process",
    list(PhonologicalProcess),
    ids=lambda p: p.value,
)
def test_every_process_has_drill(process):
    assert process in DRILL_BANK, (
        f"DRILL_BANK missing entry for process {process.value}"
    )


def test_distortion_generic_fallback_present():
    """DISTORTION form is now emitted by scoring (CTC forced-align). The
    generic fallback must exist so the message isn't silently dropped when
    no L1 signature matches.
    """
    for dom in (ErrorDomain.SEGMENTAL_CONSONANT, ErrorDomain.SEGMENTAL_VOWEL):
        assert (dom, ErrorForm.DISTORTION) in GENERIC_MESSAGES, (
            f"GENERIC_MESSAGES missing DISTORTION fallback for {dom.value}"
        )


@pytest.mark.parametrize(
    ("kind", "key", "tpl"),
    [
        ("L1", sig, tpl) for sig, tpl in L1_MESSAGES.items()
    ] + [
        ("PROCESS", proc, tpl) for proc, tpl in PROCESS_MESSAGES.items()
    ] + [
        ("GENERIC", key, tpl) for key, tpl in GENERIC_MESSAGES.items()
    ],
    ids=lambda x: x.value if hasattr(x, "value") else str(x),
)
def test_template_slots_are_documented(kind, key, tpl):
    """No template may reference a slot name outside ALLOWED_SLOTS — the
    builder's ``.format(canonical=..., realized=..., syllable=...)`` call
    would raise KeyError otherwise.
    """
    fields = {
        fname
        for _, fname, _, _ in string.Formatter().parse(tpl)
        if fname
    }
    extra = fields - ALLOWED_SLOTS
    assert not extra, (
        f"{kind} template for {key} references unknown slots: {extra}"
    )


def test_drill_bank_lists_are_non_empty():
    """A registered drill entry with zero words confuses the UI — guard it."""
    for key, words in DRILL_BANK.items():
        assert words, f"DRILL_BANK[{key}] is empty"
        assert all(isinstance(w, str) and w for w in words), (
            f"DRILL_BANK[{key}] contains an empty word"
        )

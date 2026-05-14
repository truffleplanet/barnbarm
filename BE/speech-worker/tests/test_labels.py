"""resolve_type_label priority + L1/Process/Domain coverage."""

from __future__ import annotations

import pytest

from bareun_common.schemas import DiagnosisTags
from bareun_common.taxonomy import (
    ErrorDomain,
    ErrorForm,
    L1Signature,
    PhonologicalProcess,
    UtteranceType,
)

from app.adapters.labels import (
    DOMAIN_LABELS,
    L1_SIGNATURE_LABELS,
    PROCESS_LABELS,
    resolve_type_label,
)
from bareun_feedback.l1_signatures import PROSODIC_SIGNATURES_NOT_MATCHED


def _tags(**kwargs) -> DiagnosisTags:
    return DiagnosisTags(utterance_type=UtteranceType.VALID_ATTEMPT, **kwargs)


def test_priority_l1_beats_process_and_domain():
    tags = _tags(
        l1_signature=L1Signature.VI_CODA_LIQUID_LOSS,
        phonological_process=PhonologicalProcess.NASALIZATION,
        error_form=ErrorForm.SUBSTITUTION,
        error_domain=ErrorDomain.SEGMENTAL_CONSONANT,
    )
    assert resolve_type_label(tags) == "종성 ㄹ"


def test_process_beats_domain():
    tags = _tags(
        phonological_process=PhonologicalProcess.NASALIZATION,
        error_form=ErrorForm.SUBSTITUTION,
        error_domain=ErrorDomain.SEGMENTAL_CONSONANT,
    )
    assert resolve_type_label(tags) == "비음화"


def test_domain_fallback():
    tags = _tags(
        error_form=ErrorForm.SUBSTITUTION,
        error_domain=ErrorDomain.SEGMENTAL_VOWEL,
    )
    assert resolve_type_label(tags) == "모음 발음"


def test_unknown_falls_back():
    """No tags at all → safe placeholder."""
    tags = _tags()
    assert resolve_type_label(tags) == "발음 오류"


@pytest.mark.parametrize(
    "sig",
    list(set(L1Signature) - PROSODIC_SIGNATURES_NOT_MATCHED),
    ids=lambda s: s.value,
)
def test_every_non_prosodic_l1_has_label(sig):
    """Coverage guard: every reachable L1 must have a user-facing type."""
    assert sig in L1_SIGNATURE_LABELS, f"missing label for {sig.value}"


@pytest.mark.parametrize("proc", list(PhonologicalProcess), ids=lambda p: p.value)
def test_every_process_has_label(proc):
    assert proc in PROCESS_LABELS, f"missing label for {proc.value}"


def test_tensification_processes_share_label():
    """The 5 TENSIFICATION_* processes all surface as '경음화' per contract."""
    tensification = [
        p
        for p in PhonologicalProcess
        if p.value.startswith("TENSIFICATION_")
    ]
    assert tensification, "expected at least one TENSIFICATION_* member"
    for p in tensification:
        assert PROCESS_LABELS[p] == "경음화"


def test_domain_table_covers_real_fallbacks():
    """SEGMENTAL_* domains must have labels; prosody/rule domains too."""
    for d in (
        ErrorDomain.SEGMENTAL_CONSONANT,
        ErrorDomain.SEGMENTAL_VOWEL,
        ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE,
    ):
        assert d in DOMAIN_LABELS

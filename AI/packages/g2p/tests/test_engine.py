"""Integration tests for g2pk2 trace extraction.

These need g2pk2 + mecab-ko installed, so they live separately from the
pure-Python ``test_frontend.py`` cases. The recognizer instance is
shared across the module to amortize the ~1s mecab-ko dictionary load.
"""

from __future__ import annotations

import pytest

g2pk2 = pytest.importorskip("g2pk2")

from bareun_common.taxonomy import PhonologicalProcess
from bareun_g2p.engine import install_patches, trace_g2p
from bareun_g2p.frontend import to_g2p_result


@pytest.fixture(scope="module")
def g2p():
    install_patches()
    return g2pk2.G2p()


def _rule_ids(steps):
    return [s.rule_ids for s in steps]


def test_install_patches_is_idempotent():
    install_patches()
    install_patches()  # second call must not raise / re-wrap.


def test_single_rule_nasalization(g2p):
    surface, steps = trace_g2p(g2p, "국물")
    assert surface == "궁물"
    assert _rule_ids(steps) == [("18",)]


def test_single_rule_lateralization(g2p):
    surface, steps = trace_g2p(g2p, "신라")
    assert surface == "실라"
    assert _rule_ids(steps) == [("20",)]


def test_single_rule_palatalization(g2p):
    surface, steps = trace_g2p(g2p, "굳이")
    assert surface == "구지"
    assert _rule_ids(steps) == [("17",)]


def test_single_rule_aspiration(g2p):
    surface, steps = trace_g2p(g2p, "좋고")
    assert surface == "조코"
    assert _rule_ids(steps) == [("12",)]


def test_single_rule_h_deletion(g2p):
    surface, steps = trace_g2p(g2p, "좋아")
    assert surface == "조아"
    assert _rule_ids(steps) == [("12.4",)]


def test_resyllabification(g2p):
    surface, steps = trace_g2p(g2p, "옷이")
    assert surface == "오시"
    assert _rule_ids(steps) == [("13",)]


def test_multi_step_balb_irregular(g2p):
    """밟다 → 밥따 must trigger 25항 (어간 경음화) then 10.1 (밟- 다만)."""
    surface, steps = trace_g2p(g2p, "밟다")
    assert surface == "밥따"
    rids = [rid for s in steps for rid in s.rule_ids]
    assert "25" in rids
    assert "10.1" in rids


def test_multi_step_neolb(g2p):
    """넓다 → 널따 must apply 25항 then 10항."""
    surface, steps = trace_g2p(g2p, "넓다")
    assert surface == "널따"
    rids = [rid for s in steps for rid in s.rule_ids]
    assert "25" in rids
    assert "10" in rids


def test_to_g2p_result_populates_rule_traces():
    result = to_g2p_result("국물")
    assert result.pronunciation == "궁물"
    assert result.phoneme_seq == "ㄱㅜㅇ ㅁㅜㄹ"
    assert len(result.rule_traces) == 1
    trace = result.rule_traces[0]
    assert trace.rule_id == PhonologicalProcess.NASALIZATION.value
    assert trace.name == "비음화"
    # Span should land on the first syllable where ㄱ→ㅇ happens.
    assert trace.char_span[0] == 0
    assert trace.char_span[1] >= 1


def test_to_g2p_result_drops_untagged_steps():
    """Steps whose g2pk2 rule_ids don't map to our 14-process taxonomy
    (e.g. 5.x 모음 변동, untagged table.csv cells) must not surface as
    RuleTrace entries.
    """
    # 시계 triggers 5.2항 (예 → 에) which we deliberately drop.
    result = to_g2p_result("시계")
    for trace in result.rule_traces:
        # Every surfaced trace must correspond to a known process value.
        assert trace.rule_id in {p.value for p in PhonologicalProcess}


def test_to_g2p_result_multistep_preserves_order():
    """Multi-step rewrites preserve g2pk2's application order in rule_traces."""
    result = to_g2p_result("밟다")
    assert result.pronunciation == "밥따"
    process_seq = [t.rule_id for t in result.rule_traces]
    # 25항(TENSIFICATION_NASAL_STEM) must precede 10.1(CLUSTER_SIMPLIFICATION).
    nasal_stem = PhonologicalProcess.TENSIFICATION_NASAL_STEM.value
    cluster = PhonologicalProcess.CLUSTER_SIMPLIFICATION.value
    assert nasal_stem in process_seq
    assert cluster in process_seq
    assert process_seq.index(nasal_stem) < process_seq.index(cluster)


def test_concurrent_calls_dont_share_traces(g2p):
    """ContextVar must isolate traces between sequential calls (smoke test
    for the contextvar reset path; real concurrency would need threading).
    """
    _, s1 = trace_g2p(g2p, "국물")
    _, s2 = trace_g2p(g2p, "사과")  # no phonological rules fire
    assert len(s1) >= 1
    assert s2 == []

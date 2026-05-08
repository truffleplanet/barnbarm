"""g2pk2 rule_id ↔ :class:`PhonologicalProcess` mapping.

g2pk2's internal rule_ids follow the 표준발음법 항목 numbering verbatim
(e.g. ``"18"`` for 비음화, ``"12.4"`` for ㅎ탈락). Our diagnosis taxonomy
groups several of those항목s into one process — :data:`G2PK_RULE_TO_PROCESS`
collapses many-to-one. Rules that don't correspond to any process in our
14-member enum (e.g. 5항 모음 변동, 15·16항) map to ``None`` and surface
as untagged trace steps in the :class:`G2PResult`.

The forward direction (process → standard rule IDs) lives in
:data:`bareun_common.taxonomy.PHONOLOGICAL_PROCESS_TO_STANDARD_RULES`;
this module is its inverse plus the g2pk2-specific sub-항목 IDs (10.1,
11.1, 12.4, 5.x).
"""

from __future__ import annotations

from typing import Final

from bareun_common.taxonomy import PhonologicalProcess

P = PhonologicalProcess

G2PK_RULE_TO_PROCESS: Final[dict[str, PhonologicalProcess | None]] = {
    # 5항 다만 1~4 — 모음 ㅖ/ㅢ 변동. 우리 14-process에는 없음.
    "5.1": None,
    "5.2": None,
    "5.3": None,
    "5.4.1": None,
    "5.4.2": None,
    # 9항 — 어말/자음 앞 받침 7개로 중화.
    "9": P.CODA_NEUTRALIZATION,
    # 10·11항 + 다만 — 겹받침 단순화. 10.1=밟-/넓- 예외, 11.1=ㄺ+ㄱ 예외.
    "10": P.CLUSTER_SIMPLIFICATION,
    "10.1": P.CLUSTER_SIMPLIFICATION,
    "11": P.CLUSTER_SIMPLIFICATION,
    "11.1": P.CLUSTER_SIMPLIFICATION,
    # 12항 — 격음화(1) / ㅎ탈락(4). g2pk2는 메인 셀에 "12"만 박고
    # ㅎ탈락은 "12.4"로 따로 식별하므로 분리 매핑.
    "12": P.ASPIRATION,
    "12.4": P.H_DELETION,
    # 13·14항 — 연음(단/겹). 우리 enum은 둘 다 RESYLLABIFICATION.
    "13": P.RESYLLABIFICATION,
    "14": P.RESYLLABIFICATION,
    # 15항 — 어말 받침 + 실질형태소 ㅏㅓㅗㅜㅟ. g2pk2는 link3에서 주석
    # 처리되어 거의 발화 안 됨; 우리 14-process에 없음.
    "15": None,
    # 16항 — 한글 자모 명칭(디귿 등). 우리 14-process에 없음.
    "16": None,
    # 17항 — 구개음화.
    "17": P.PALATALIZATION,
    # 18·19항 — 비음화 (장애음 + ㄴ/ㅁ → 비음 / ㄴ·ㅁ + ㄹ → ㄴ).
    "18": P.NASALIZATION,
    "19": P.NASALIZATION,
    # 20항 — 유음화 (ㄴ ↔ ㄹ).
    "20": P.LATERALIZATION,
    # 21·22항 — g2pk2 rules.txt 누락. 우리도 다루지 않음.
    "21": None,
    "22": None,
    # 23항 — 장애음 받침 뒤 평장음 경음화 (무조건 적용).
    "23": P.TENSIFICATION_OBSTRUENT,
    # 24·25항 — 용언 어간말 (비음/유음/겹받침) + 어미 평장음 → 경음.
    "24": P.TENSIFICATION_NASAL_STEM,
    "25": P.TENSIFICATION_NASAL_STEM,
    # 26항 — 한자어 ㄹ 받침 + ㄷㅅㅈ → 경음.
    "26": P.TENSIFICATION_SINOKOREAN_L,
    # 27항 — 관형사형 -(으)ㄹ + 평장음 → 경음.
    "27": P.TENSIFICATION_PROSPECTIVE_L,
    # 28·30항 — 사이시옷/사잇소리 (합성어 경음화).
    "28": P.TENSIFICATION_COMPOUND,
    "30": P.TENSIFICATION_COMPOUND,
    # 29항 — ㄴ첨가.
    "29": P.N_INSERTION,
}


def map_rule_ids(rule_ids: tuple[str, ...]) -> list[PhonologicalProcess]:
    """Map a step's g2pk2 rule_ids to deduplicated :class:`PhonologicalProcess`.

    A single trace step may carry multiple rule_ids when the table.csv
    cell encodes a composite (e.g. ``"9/23"`` = 받침 중화 + 경음화 한 번에).
    Rule IDs that don't have a matching process (or are explicitly
    ``None``) are dropped silently — callers see "no tagged process for
    this step" and can decide to surface it as untagged.
    """
    seen: list[PhonologicalProcess] = []
    for rid in rule_ids:
        proc = G2PK_RULE_TO_PROCESS.get(rid)
        if proc is None:
            continue
        if proc not in seen:
            seen.append(proc)
    return seen


__all__ = ["G2PK_RULE_TO_PROCESS", "map_rule_ids"]

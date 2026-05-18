#!/usr/bin/env python
"""L1Signature 동기화 lint 스크립트.

taxonomy.py 의 ``L1Signature`` enum을 source of truth로 삼아 다음 5개 파일의
키 셋과 비교한다:

1. AI/packages/feedback/src/bareun_feedback/l1_signatures.py  (PATTERNS)
2. AI/packages/feedback/src/bareun_feedback/templates.py      (L1_MESSAGES, DRILL_BANK)
3. BE/speech-worker/app/adapters/labels.py                    (L1_SIGNATURE_LABELS)
4. BE/conversation-worker/app/core/weaknesses.py              (L1_SIGNATURE_LABELS, DRILL_HINTS)
5. BE/core-service/.../user/util/L1SignatureLabels.kt         (LABELS map)

각 파일의 키 셋과 enum 멤버를 비교해:
  - **missing**: enum에 있는데 파일에 없는 시그니처
  - **orphan**: 파일에 있는데 enum에 없는 시그니처 (오타 등)

의도된 비활성 시그니처(prosodic P2 3종)는 INTENTIONAL_INACTIVE 화이트리스트로
분리 — missing 판정에서 제외.

사용법::

    cd AI
    uv run python scripts/check_l1_label_sync.py

exit code:
    0 — 완전 동기화 (missing/orphan 0건, 화이트리스트 제외)
    1 — 차이 발견 (missing > 0 또는 orphan > 0)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

# ---------------------------------------------------------------------------
# 리포지토리 루트 자동 탐색 (이 스크립트가 AI/scripts/ 에 있음)
# ---------------------------------------------------------------------------

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent.parent  # S14P31A302/

# ---------------------------------------------------------------------------
# 의도된 비활성 시그니처 화이트리스트
#
# 이 시그니처들은 L1Signature enum에 존재하지만 현재 파일에서 누락돼도
# lint 실패로 처리하지 않는다. 모두 prosodic P2 플레이스홀더 — F0/duration
# 피처가 없는 현 ASR로는 매칭 불가능. 미래 prosody-aware 매처 도입 시
# 화이트리스트에서 제거하고 6곳 모두 추가한다.
# ---------------------------------------------------------------------------

INTENTIONAL_INACTIVE: frozenset[str] = frozenset({
    "ZH_TONAL_INTERFERENCE",
    "JA_MORA_TIMING",
    "VI_TONAL_INTERFERENCE",
})


# ---------------------------------------------------------------------------
# 파일 경로 정의
# ---------------------------------------------------------------------------

_AI = _REPO_ROOT / "AI"
_BE = _REPO_ROOT / "BE"

FILE_PATHS: dict[str, Path] = {
    "l1_signatures.py":
        _AI / "packages/feedback/src/bareun_feedback/l1_signatures.py",
    "templates.py":
        _AI / "packages/feedback/src/bareun_feedback/templates.py",
    "labels.py (speech-worker)":
        _BE / "speech-worker/app/adapters/labels.py",
    "weaknesses.py (conv-worker)":
        _BE / "conversation-worker/app/core/weaknesses.py",
    "L1SignatureLabels.kt":
        _BE / "core-service/src/main/kotlin/com/barnbarm/coreservice"
              "/domain/user/util/L1SignatureLabels.kt",
}

TAXONOMY_PATH = _AI / "packages/common/src/bareun_common/taxonomy.py"


# ---------------------------------------------------------------------------
# 소스 of truth — taxonomy.py 에서 L1Signature enum 멤버 추출
# ---------------------------------------------------------------------------

def load_enum_members() -> frozenset[str]:
    """taxonomy.py 를 텍스트 파싱해 L1Signature enum 멤버 이름 집합을 반환.

    import 방식이 아닌 정규식으로 파싱하여 패키지 설치 여부와 무관하게 동작.
    """
    text = TAXONOMY_PATH.read_text(encoding="utf-8")
    # class L1Signature(StrEnum): 블록 내부에서 NAME = "NAME" 형식 추출.
    # enum 블록 끝은 다음 class 또는 파일 끝.
    enum_block_re = re.compile(
        r"class L1Signature\(StrEnum\):(.*?)(?=^class |\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = enum_block_re.search(text)
    if not m:
        raise RuntimeError(f"L1Signature enum을 {TAXONOMY_PATH} 에서 찾을 수 없습니다.")
    block = m.group(1)
    # NAME = "VALUE" 라인에서 NAME만 추출 (주석 행 제외).
    member_re = re.compile(r"^\s{4}([A-Z][A-Z0-9_]+)\s*=\s*\"[A-Z][A-Z0-9_]+\"", re.MULTILINE)
    return frozenset(member_re.findall(block))


# ---------------------------------------------------------------------------
# 각 파일별 키 추출 함수
# ---------------------------------------------------------------------------

def _extract_py_l1signature_refs(text: str) -> frozenset[str]:
    """Python 파일에서 L1Signature.XXX 참조 또는 L1Signature["XXX"] 형식을 추출."""
    # L1Signature.MEMBER 형식
    attr_re = re.compile(r"L1Signature\.([A-Z][A-Z0-9_]+)")
    # L1Signature("VALUE") 또는 L1Signature["VALUE"] 형식은 런타임 값이지만
    # 일단 문자열 리터럴 값도 잡는다.
    str_re = re.compile(r"L1Signature\([\"']([A-Z][A-Z0-9_]+)[\"']\)")
    members = set(attr_re.findall(text)) | set(str_re.findall(text))
    return frozenset(members)


def extract_l1_signatures_py(path: Path) -> frozenset[str]:
    """l1_signatures.py — PATTERNS tuple의 signature 필드에서 추출."""
    text = path.read_text(encoding="utf-8")
    return _extract_py_l1signature_refs(text)


def extract_templates_py(path: Path) -> frozenset[str]:
    """templates.py — L1_MESSAGES dict 키 + DRILL_BANK 키에서 추출.

    DRILL_BANK 에는 PhonologicalProcess 키도 있으므로 L1Signature 참조만 필터링.
    """
    text = path.read_text(encoding="utf-8")
    return _extract_py_l1signature_refs(text)


def extract_labels_py(path: Path) -> frozenset[str]:
    """speech-worker labels.py — L1_SIGNATURE_LABELS 딕셔너리 키에서 추출."""
    text = path.read_text(encoding="utf-8")
    return _extract_py_l1signature_refs(text)


def extract_weaknesses_py(path: Path) -> frozenset[str]:
    """conversation-worker weaknesses.py — L1_SIGNATURE_LABELS + DRILL_HINTS 키."""
    text = path.read_text(encoding="utf-8")
    return _extract_py_l1signature_refs(text)


def extract_kotlin_labels(path: Path) -> frozenset[str]:
    """L1SignatureLabels.kt — mapOf("KEY" to "VALUE") 에서 KEY를 추출.

    두 가지 패턴 모두 캡처:
      - "ZH_LARYNGEAL_3WAY_CONFUSION" to "..."
      - L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION (미래 대비)
    """
    text = path.read_text(encoding="utf-8")
    # 큰따옴표 문자열 키 (현재 형식)
    str_key_re = re.compile(r'"([A-Z][A-Z0-9_]+)"\s+to\s+"')
    # 점 표기 (L1Signature.MEMBER)
    attr_re = re.compile(r"L1Signature\.([A-Z][A-Z0-9_]+)")
    members = set(str_key_re.findall(text)) | set(attr_re.findall(text))
    return frozenset(members)


# ---------------------------------------------------------------------------
# 파일→추출 함수 매핑
# ---------------------------------------------------------------------------

_EXTRACTORS: dict[str, object] = {
    "l1_signatures.py": extract_l1_signatures_py,
    "templates.py": extract_templates_py,
    "labels.py (speech-worker)": extract_labels_py,
    "weaknesses.py (conv-worker)": extract_weaknesses_py,
    "L1SignatureLabels.kt": extract_kotlin_labels,
}


# ---------------------------------------------------------------------------
# 비교 결과
# ---------------------------------------------------------------------------

class SyncResult(NamedTuple):
    file_label: str
    missing: frozenset[str]   # enum에 있는데 파일에 없음 (화이트리스트 제외)
    orphan: frozenset[str]    # 파일에 있는데 enum에 없음
    ok_count: int             # 정상 일치 수


def compare(
    enum_members: frozenset[str],
    file_keys: frozenset[str],
    file_label: str,
) -> SyncResult:
    active_enum = enum_members - INTENTIONAL_INACTIVE
    missing = active_enum - file_keys
    orphan = file_keys - enum_members
    ok_count = len(active_enum & file_keys)
    return SyncResult(
        file_label=file_label,
        missing=frozenset(missing),
        orphan=frozenset(orphan),
        ok_count=ok_count,
    )


# ---------------------------------------------------------------------------
# 출력 포매터
# ---------------------------------------------------------------------------

_COL_FILE = 36
_COL_MISSING = 8
_COL_ORPHAN = 8
_COL_OK = 6


def _header() -> str:
    return (
        f"{'파일':<{_COL_FILE}} {'MISSING':>{_COL_MISSING}} "
        f"{'ORPHAN':>{_COL_ORPHAN}} {'OK':>{_COL_OK}}"
    )


def _row(r: SyncResult) -> str:
    missing_str = str(len(r.missing)) if r.missing else "-"
    orphan_str = str(len(r.orphan)) if r.orphan else "-"
    return (
        f"{r.file_label:<{_COL_FILE}} {missing_str:>{_COL_MISSING}} "
        f"{orphan_str:>{_COL_ORPHAN}} {r.ok_count:>{_COL_OK}}"
    )


def _separator() -> str:
    return "-" * (_COL_FILE + _COL_MISSING + _COL_ORPHAN + _COL_OK + 3)


def print_detail(results: list[SyncResult]) -> None:
    for r in results:
        if r.missing:
            print(f"\n  [MISSING] {r.file_label} — enum에 있으나 파일에 없는 시그니처:")
            for sig in sorted(r.missing):
                print(f"    - {sig}")
        if r.orphan:
            print(f"\n  [ORPHAN]  {r.file_label} — 파일에 있으나 enum에 없는 시그니처 (오타?):")
            for sig in sorted(r.orphan):
                print(f"    - {sig}")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def run_check(verbose: bool = True) -> int:
    """동기화 검사를 실행하고 exit code를 반환한다.

    Parameters
    ----------
    verbose:
        True (기본) 이면 콘솔 표와 상세 목록을 출력한다. False 이면 조용히 코드만 반환
        (테스트에서 출력 억제 시 활용).

    Returns
    -------
    int
        0 — 완전 동기화, 1 — 차이 발견.
    """
    # 1. source of truth 로드
    if not TAXONOMY_PATH.exists():
        if verbose:
            print(f"오류: taxonomy.py 를 찾을 수 없습니다: {TAXONOMY_PATH}", file=sys.stderr)
        return 1

    enum_members = load_enum_members()

    # 2. 각 파일 파싱 + 비교
    results: list[SyncResult] = []
    for label, path in FILE_PATHS.items():
        if not path.exists():
            if verbose:
                print(f"경고: 파일을 찾을 수 없습니다 (스킵): {path}", file=sys.stderr)
            continue
        extractor = _EXTRACTORS[label]
        keys = extractor(path)  # type: ignore[operator]
        results.append(compare(enum_members, keys, label))

    # 3. 출력
    if verbose:
        print()
        print("L1Signature 동기화 검사 결과")
        print(f"  Source of truth: {TAXONOMY_PATH.relative_to(_REPO_ROOT)}")
        print(
            f"  Active enum 멤버: {len(enum_members)} 개 "
            f"(화이트리스트 {len(INTENTIONAL_INACTIVE)} 개 제외 → "
            f"검사 대상 {len(enum_members) - len(INTENTIONAL_INACTIVE)} 개)"
        )
        print()
        print(_header())
        print(_separator())
        for r in results:
            print(_row(r))
        print(_separator())

        total_missing = sum(len(r.missing) for r in results)
        total_orphan = sum(len(r.orphan) for r in results)
        print(f"{'합계':<{_COL_FILE}} {total_missing:>{_COL_MISSING}} {total_orphan:>{_COL_ORPHAN}}")

        if total_missing > 0 or total_orphan > 0:
            print()
            print_detail(results)

        print()
        print(f"화이트리스트(의도적 비활성): {sorted(INTENTIONAL_INACTIVE)}")

        if total_missing == 0 and total_orphan == 0:
            print()
            print("모든 파일이 완전히 동기화돼 있습니다. (exit 0)")
        else:
            print()
            print(
                f"동기화 오류: missing={total_missing}, orphan={total_orphan}. (exit 1)\n"
                "신규 L1Signature 추가 시 6곳을 모두 갱신해야 합니다:\n"
                "  1. AI/packages/common/src/bareun_common/taxonomy.py  (이미 추가됨 = source of truth)\n"
                "  2. AI/packages/feedback/src/bareun_feedback/l1_signatures.py  (PATTERNS)\n"
                "  3. AI/packages/feedback/src/bareun_feedback/templates.py  (L1_MESSAGES, DRILL_BANK)\n"
                "  4. BE/speech-worker/app/adapters/labels.py  (L1_SIGNATURE_LABELS)\n"
                "  5. BE/conversation-worker/app/core/weaknesses.py  (L1_SIGNATURE_LABELS, DRILL_HINTS)\n"
                "  6. BE/core-service/.../user/util/L1SignatureLabels.kt  (LABELS)"
            )

    any_missing = any(r.missing for r in results)
    any_orphan = any(r.orphan for r in results)
    return 1 if (any_missing or any_orphan) else 0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="L1Signature 6개 파일 동기화 lint 검사",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="출력 억제 (exit code만 반환)",
    )
    args = parser.parse_args()
    sys.exit(run_check(verbose=not args.quiet))

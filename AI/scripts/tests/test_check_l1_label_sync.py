"""check_l1_label_sync.py 유닛 테스트.

테스트 항목:
1. 의도된 비활성 시그니처(화이트리스트 3종)가 missing 판정에서 제외되는지.
2. 가상 missing/orphan 케이스가 정확히 검출되는지.
3. 완전 동기화 상태에서 exit 0 반환.
4. 실제 파일들에 대해 스크립트가 종료 코드 0을 반환하는지 (통합 검사).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# check_l1_label_sync 를 경로 기반으로 import
_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_SCRIPTS_DIR))

import check_l1_label_sync as sync  # noqa: E402


# ---------------------------------------------------------------------------
# 단위 테스트 헬퍼 — compare() 직접 호출
# ---------------------------------------------------------------------------


def _compare(enum_members: set[str], file_keys: set[str]) -> sync.SyncResult:
    return sync.compare(
        frozenset(enum_members),
        frozenset(file_keys),
        file_label="test_file",
    )


class TestWhitelist:
    """의도된 비활성 시그니처(화이트리스트)가 missing으로 잡히지 않아야 한다."""

    def test_prosodic_trio_not_missing(self):
        """화이트리스트 3종이 파일에 없어도 missing 0."""
        prosodic_trio = {"ZH_TONAL_INTERFERENCE", "JA_MORA_TIMING", "VI_TONAL_INTERFERENCE"}
        # enum: 화이트리스트만 포함
        # file: 아무것도 없음
        result = _compare(enum_members=prosodic_trio, file_keys=set())
        assert len(result.missing) == 0, (
            f"화이트리스트 시그니처가 missing으로 잡힘: {result.missing}"
        )
        assert len(result.orphan) == 0

    def test_whitelist_constant_matches_known_values(self):
        """INTENTIONAL_INACTIVE 화이트리스트가 정확히 3종인지 확인."""
        expected = {"ZH_TONAL_INTERFERENCE", "JA_MORA_TIMING", "VI_TONAL_INTERFERENCE"}
        assert sync.INTENTIONAL_INACTIVE == frozenset(expected), (
            f"화이트리스트 내용이 예상과 다릅니다: {sync.INTENTIONAL_INACTIVE}"
        )

    def test_active_sig_not_in_whitelist(self):
        """실제 활성 시그니처는 화이트리스트에 없어야 한다."""
        active_sigs = {
            "VI_CODA_LIQUID_LOSS",
            "ZH_LARYNGEAL_3WAY_CONFUSION",
            "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE",
            "VI_VOWEL_HEIGHT_MERGER",
        }
        for sig in active_sigs:
            assert sig not in sync.INTENTIONAL_INACTIVE, (
                f"활성 시그니처 {sig}가 화이트리스트에 잘못 포함돼 있습니다."
            )


class TestMissingOrphanDetection:
    """가상 missing/orphan 케이스가 정확히 검출되어야 한다."""

    def test_missing_detected(self):
        """enum에 있는 시그니처가 파일에 없으면 missing으로 검출."""
        enum_members = {"ZH_VOWEL_EO_O_MERGER", "VI_CODA_LIQUID_LOSS", "NEW_SIGNATURE"}
        file_keys = {"ZH_VOWEL_EO_O_MERGER", "VI_CODA_LIQUID_LOSS"}
        result = _compare(enum_members, file_keys)
        assert "NEW_SIGNATURE" in result.missing
        assert len(result.missing) == 1

    def test_orphan_detected(self):
        """파일에 있는 시그니처가 enum에 없으면 orphan으로 검출."""
        enum_members = {"ZH_VOWEL_EO_O_MERGER"}
        file_keys = {"ZH_VOWEL_EO_O_MERGER", "ZH_VOWEL_EO_O_MERGER_TYPO"}
        result = _compare(enum_members, file_keys)
        assert "ZH_VOWEL_EO_O_MERGER_TYPO" in result.orphan
        assert len(result.orphan) == 1

    def test_both_missing_and_orphan(self):
        """missing과 orphan이 동시에 검출돼야 한다."""
        enum_members = {"SIG_A", "SIG_B"}
        file_keys = {"SIG_B", "SIG_TYPO"}
        result = _compare(enum_members, file_keys)
        assert "SIG_A" in result.missing
        assert "SIG_TYPO" in result.orphan

    def test_ok_count_correct(self):
        """정상 일치 카운트가 맞는지 확인."""
        enum_members = {"SIG_A", "SIG_B", "SIG_C"}
        # SIG_C는 화이트리스트 아니므로 active_enum에서 빠지지 않음.
        file_keys = {"SIG_A", "SIG_B"}
        result = _compare(enum_members, file_keys)
        # SIG_A, SIG_B 둘 다 맞음
        assert result.ok_count == 2

    def test_perfect_sync_no_missing_no_orphan(self):
        """완전 동기화 시 missing=0, orphan=0."""
        enum_members = {"SIG_A", "SIG_B"}
        file_keys = {"SIG_A", "SIG_B"}
        result = _compare(enum_members, file_keys)
        assert len(result.missing) == 0
        assert len(result.orphan) == 0

    def test_whitelist_excluded_from_missing_in_mix(self):
        """화이트리스트 + 실제 active 시그니처 혼합 시, 화이트리스트만 제외."""
        enum_members = {
            "ZH_TONAL_INTERFERENCE",  # 화이트리스트
            "VI_CODA_LIQUID_LOSS",    # 활성
            "SOME_NEW_SIG",           # 활성 (미추가)
        }
        file_keys = {"VI_CODA_LIQUID_LOSS"}  # 파일에는 활성 시그니처 1개만

        result = _compare(enum_members, file_keys)
        # ZH_TONAL_INTERFERENCE: 화이트리스트 → missing 제외
        # SOME_NEW_SIG: 활성 → missing
        assert "ZH_TONAL_INTERFERENCE" not in result.missing
        assert "SOME_NEW_SIG" in result.missing
        assert len(result.missing) == 1


class TestRunCheck:
    """run_check() 실제 파일 통합 테스트."""

    def test_run_check_exit_code_zero(self):
        """실제 파일들 기준 동기화가 완전하면 exit code 0."""
        exit_code = sync.run_check(verbose=False)
        assert exit_code == 0, (
            "L1Signature 동기화 불일치 발견. "
            "`uv run python scripts/check_l1_label_sync.py` 를 실행해 상세 내용을 확인하세요."
        )

    def test_taxonomy_path_exists(self):
        """taxonomy.py 경로가 실제로 존재하는지 확인."""
        assert sync.TAXONOMY_PATH.exists(), (
            f"taxonomy.py 를 찾을 수 없습니다: {sync.TAXONOMY_PATH}"
        )

    def test_all_target_files_exist(self):
        """검사 대상 5개 파일이 모두 존재하는지 확인."""
        missing_files = [
            label for label, path in sync.FILE_PATHS.items() if not path.exists()
        ]
        assert not missing_files, (
            f"검사 대상 파일이 없습니다: {missing_files}"
        )

    def test_load_enum_members_returns_nonempty(self):
        """taxonomy.py 에서 enum 멤버가 실제로 추출되는지 확인."""
        members = sync.load_enum_members()
        assert len(members) > 0
        # 알려진 멤버가 포함되는지 확인
        assert "VI_CODA_LIQUID_LOSS" in members
        assert "ZH_TONAL_INTERFERENCE" in members
        assert "VI_VOWEL_HEIGHT_MERGER" in members

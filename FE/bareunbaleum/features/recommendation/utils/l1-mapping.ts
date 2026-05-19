import type { LearnerL1 } from "@/features/recommendation/data/sentences";

/**
 * BE의 ``nationalCode`` 문자열을 P2.10 추천 패널이 사용하는 ``LearnerL1`` 토큰으로 매핑.
 *
 * 회원가입 폼(``features/auth/components/signup-form.tsx``)에서는 한글 라벨
 * ("일본" / "중국" / "베트남")로 ``nationalCode``를 전송하고 있어, BE 응답도
 * 동일 한글 라벨로 돌아온다. 동시에 일부 BE 환경에서는 ISO/대문자 코드
 * ("JAPAN", "CHINA", "VIETNAM")도 사용될 가능성이 있으므로 두 형태 모두 허용한다.
 *
 * 인식되지 않는 코드(``null`` / 기타 국적)는 ``null``을 반환하며,
 * 호출 측은 이 경우 "비로그인과 동일한 일반 추천만 노출" 처리한다.
 */
export function mapNationalCodeToL1(nationalCode: string | null | undefined): LearnerL1 | null {
    if (!nationalCode) return null;

    const normalized = nationalCode.trim().toUpperCase();

    if (normalized === "VIETNAM" || nationalCode.trim() === "베트남") return "VI";
    if (normalized === "CHINA" || nationalCode.trim() === "중국") return "ZH";
    if (normalized === "JAPAN" || nationalCode.trim() === "일본") return "JA";

    return null;
}

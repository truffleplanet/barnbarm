export interface MyInfoResult {
    nickname: string;
    email: string;
    attendanceStreak: number;
    imageUrl?: string;
    /**
     * 회원가입 시 선택한 국적 코드. BE 응답 스키마에 따라 한글 라벨
     * ("일본" / "중국" / "베트남") 혹은 대문자 ISO 코드("JAPAN" / "CHINA" / "VIETNAM")가
     * 도착할 수 있다. 일부 환경(레거시 / 비로그인)에서는 누락되므로 ``optional``.
     *
     * P2.10 추천 패널은 ``mapNationalCodeToL1``으로 ``LearnerL1`` 토큰을 도출한다.
     */
    nationalCode?: string | null;
    /**
     * P3.15 — 맞춤 진단 완료 여부. false 이면 FE 가 onboarding 유도 dialog를 표시한다.
     * 신규/기존 미진단 사용자는 false 로 내려온다.
     * 레거시 환경에서 필드가 누락될 경우를 대비해 optional 처리.
     */
    placementCompleted?: boolean;
}

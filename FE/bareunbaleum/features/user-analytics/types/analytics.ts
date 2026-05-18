/**
 * P2.9 — 학습 분석 마이페이지 응답 타입.
 *
 * BE Kotlin DTO 와 1:1 동기화:
 *   ``BE/core-service/.../domain/user/dto/response/UserAnalyticsResponse.kt``
 *
 * 모든 필드는 ``/api/v1/users/analytics`` GET 응답에서 그대로 매핑된다.
 * 신규 사용자의 경우 array 가 비고 ``accuracyTrend`` 는 null 이며, FE 는
 * empty state 분기로 처리한다.
 */

export interface UserAnalyticsResult {
    /** 총 발음 시도 수 (user_practices row count). */
    totalPractices: number;
    /** 오답노트 저장 수 (distinct practice 단위, feedback 1+개). */
    totalBookmarks: number;
    /** 현재 출석 연속일. */
    attendanceStreak: number;
    /** 인사말 노출용 닉네임. */
    nickname: string;
    /** 자주 등장한 음운 변화 TOP 5. */
    weakPhonologicalProcesses: WeakProcessItem[];
    /** 자주 등장한 L1 시그니처 TOP 5 (한국어 라벨 동봉). */
    weakL1Signatures: WeakSignatureItem[];
    /** 최근 7일 일별 활동. 길이는 항상 7, 활동 없는 날은 ``count=0``. */
    recentActivity: DailyActivityItem[];
    /** 7일·30일 평균 정확도. 데이터 부족 시 객체 자체가 null. */
    accuracyTrend: AccuracyTrend | null;
}

export interface WeakProcessItem {
    /** 음운 변화 라벨. 이미 한국어로 들어온다 (예: "비음화"). */
    type: string;
    /** 해당 라벨의 누적 등장 횟수. */
    count: number;
}

export interface WeakSignatureItem {
    /** 원본 L1 signature 키 (예: "VI_CODA_LIQUID_LOSS"). */
    l1Signature: string;
    /** 한국어 라벨 (BE 가 labels.py 와 동기화한 매핑으로 채움). 알 수 없는 키는 키 그대로. */
    label: string;
    /** 해당 signature 의 누적 등장 횟수. */
    count: number;
}

export interface DailyActivityItem {
    /** ISO 날짜 (예: "2026-05-12"). */
    date: string;
    /** 해당 날짜의 발음 시도 수. */
    count: number;
}

export interface AccuracyTrend {
    /** 최근 7일 평균 정확도 (0.0 ~ 1.0). 데이터 부족 시 null. */
    last7Days: number | null;
    /** 최근 30일 평균 정확도 (0.0 ~ 1.0). 데이터 부족 시 null. */
    last30Days: number | null;
}

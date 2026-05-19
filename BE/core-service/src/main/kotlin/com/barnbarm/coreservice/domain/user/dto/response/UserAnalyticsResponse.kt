package com.barnbarm.coreservice.domain.user.dto.response

import io.swagger.v3.oas.annotations.media.Schema
import java.time.LocalDate

/**
 * P2.9 — 학습 분석 마이페이지에서 사용하는 종합 통계 응답.
 *
 * 모든 집계는 호출한 사용자(JWT principal) 의 ``user_practice_feedbacks`` 와
 * ``user_practices`` 데이터를 대상으로 한다. 게임화 메커닉(포인트 등)은 의도적으로
 * 포함하지 않으며, 학습 진도·약점·추천을 노출하기 위한 데이터만 담는다.
 */
@Schema(description = "학습 분석 통계 응답")
data class UserAnalyticsResponse(
    @Schema(description = "총 발음 시도 수(user_practices row count)", example = "42")
    val totalPractices: Long,

    @Schema(description = "오답노트 저장 수(피드백이 1개 이상인 practice 수)", example = "18")
    val totalBookmarks: Long,

    @Schema(description = "현재 출석 연속일", example = "5")
    val attendanceStreak: Int,

    @Schema(description = "사용자 닉네임", example = "홍길동")
    val nickname: String,

    @Schema(description = "약점 음운 변화 TOP 5 (자주 등장한 feedback.type)")
    val weakPhonologicalProcesses: List<WeakProcessItem>,

    @Schema(description = "약점 L1 시그니처 TOP 5 (자주 등장한 phonemeResults.l1Signature)")
    val weakL1Signatures: List<WeakSignatureItem>,

    @Schema(description = "최근 7일 일별 학습 활동 (날짜순 ascending). 데이터가 없는 날은 count=0.")
    val recentActivity: List<DailyActivityItem>,

    @Schema(description = "정확도 추세 (옵션). 데이터 부족 시 null. 0.0 ~ 1.0 범위의 평균 정답 비율.")
    val accuracyTrend: AccuracyTrend?,
)

@Schema(description = "약점 음운 변화 한 건")
data class WeakProcessItem(
    @Schema(description = "음운 변화 라벨 (한국어 노출용)", example = "비음화")
    val type: String,
    @Schema(description = "해당 라벨의 누적 등장 횟수", example = "18")
    val count: Long,
)

@Schema(description = "약점 L1 시그니처 한 건")
data class WeakSignatureItem(
    @Schema(description = "원본 L1 signature 키", example = "VI_CODA_LIQUID_LOSS")
    val l1Signature: String,
    @Schema(description = "한국어 라벨 (labels.py 동기화). 알 수 없는 signature는 키를 그대로 노출.")
    val label: String,
    @Schema(description = "해당 signature의 누적 등장 횟수(틀린 phonemeResults 기준)", example = "24")
    val count: Long,
)

@Schema(description = "최근 7일 일별 활동 한 건")
data class DailyActivityItem(
    @Schema(description = "활동 날짜 (UTC 기준)", example = "2026-05-12")
    val date: LocalDate,
    @Schema(description = "해당 날짜의 발음 시도 수", example = "3")
    val count: Long,
)

@Schema(description = "정확도 추세 — last7Days / last30Days. 데이터 부족 시 null 필드.")
data class AccuracyTrend(
    @Schema(description = "최근 7일 평균 정확도 (0.0 ~ 1.0). 데이터 부족 시 null.", example = "0.78")
    val last7Days: Double?,
    @Schema(description = "최근 30일 평균 정확도 (0.0 ~ 1.0). 데이터 부족 시 null.", example = "0.71")
    val last30Days: Double?,
)

package com.barnbarm.coreservice.domain.speech.dto.response

import com.barnbarm.coreservice.domain.user.entity.UserPractice
import com.barnbarm.coreservice.domain.user.entity.UserPracticeFeedback
import io.swagger.v3.oas.annotations.media.Schema
import java.time.LocalDateTime

/**
 * WS4 — phoneme-level 결과를 FE까지 노출. 키 이름은 FE TypeScript의
 * `PronunciationResultItem`과 동일(camelCase) — `phonemeResults`, `recognizedText`,
 * `notice`. 모두 nullable이라 legacy 데이터(WS4 이전 저장분)는 새 필드 없이 응답된다.
 *
 * P2.11 — retry 이력 필드: `previousUserPronunciation`, `attemptCount`,
 * `lastAttemptedAt`. 신규 북마크(첫 저장)는 default 값으로 채워진다.
 */
@Schema(description = "취약 발음 북마크 응답")
data class BookmarkResponse(
    @Schema(description = "북마크 ID", example = "1")
    val id: Long,

    @Schema(description = "원문", example = "밥을")
    val original: String?,

    @Schema(description = "표준 발음", example = "바블")
    val standardPronunciation: String?,

    @Schema(description = "사용자 발음 (최신 시도)", example = "밥를")
    val userPronunciation: String?,

    @Schema(description = "피드백 목록")
    val feedback: List<FeedbackResponse>,

    @Schema(description = "음소 단위 진단(WS0). 레거시 데이터에는 null.")
    val phonemeResults: List<PhonemeResultResponse>?,

    @Schema(description = "사용자 발음의 한글 재구성(WS2). 레거시 데이터에는 null.")
    val recognizedText: String?,

    @Schema(description = "발음 진단 안내(WS0). 레거시 데이터에는 null.")
    val notice: NoticeResponse?,

    @Schema(description = "저장 시각", example = "2025-07-15T10:06:00")
    val createdAt: LocalDateTime,

    // ── P2.11 retry 필드 ──────────────────────────────────────────────────────
    @Schema(description = "직전 시도의 사용자 발음. 첫 저장(attemptCount=1) 시 null.", example = "밥를")
    val previousUserPronunciation: String? = null,

    @Schema(description = "누적 시도 횟수. 최초 저장 = 1.", example = "2")
    val attemptCount: Int = 1,

    @Schema(description = "마지막 retry 시각. 최초 저장 시 null.", example = "2025-07-15T10:20:00")
    val lastAttemptedAt: LocalDateTime? = null,
    // ─────────────────────────────────────────────────────────────────────────
) {
    companion object {
        @Suppress("UNCHECKED_CAST")
        fun from(practice: UserPractice): BookmarkResponse {
            val payload = practice.feedbackJson
            val phonemeRaw = payload?.get("phonemeResults") as? List<Map<String, Any?>>
            val noticeRaw = payload?.get("notice") as? Map<String, Any?>
            val recognized = payload?.get("recognizedText") as? String

            return BookmarkResponse(
                id = practice.id,
                original = practice.originalText,
                standardPronunciation = practice.standardPronunciation,
                userPronunciation = practice.userPronunciation,
                feedback = practice.feedbacks.map { FeedbackResponse.from(it) },
                phonemeResults = phonemeRaw?.map { PhonemeResultResponse.from(it) },
                recognizedText = recognized,
                notice = noticeRaw?.let { NoticeResponse.from(it) },
                createdAt = practice.createdAt,
                previousUserPronunciation = practice.previousUserPronunciation,
                attemptCount = practice.attemptCount,
                lastAttemptedAt = practice.lastAttemptedAt,
            )
        }
    }
}

@Schema(description = "발음 피드백")
data class FeedbackResponse(
    @Schema(description = "발음 오류 유형", example = "연음 법칙")
    val type: String?,

    @Schema(description = "피드백 내용", example = "원래 발음은 '바블'인데 '밥를'로 발음되었습니다.")
    val content: String?,
) {
    companion object {
        fun from(feedback: UserPracticeFeedback) = FeedbackResponse(
            type = feedback.pronunciationType,
            content = feedback.content,
        )
    }
}

/** WS0 contract — FE/TS의 `PhonemeResult`와 1:1 동기화. */
@Schema(description = "음소 단위 진단")
data class PhonemeResultResponse(
    @Schema(description = "표준 음소", example = "ㄴ")
    val canonical: String,
    @Schema(description = "실제 발음된 음소(omission 시 null)", example = "ㅇ")
    val realized: String?,
    @Schema(description = "음소 단위 정답 여부")
    val isCorrect: Boolean,
    @Schema(description = "단어 내 0-base 음절 인덱스", example = "1")
    val syllableIndex: Int,
    @Schema(
        description = "errorForm — SUBSTITUTION/OMISSION/INSERTION/DISTORTION. isCorrect=true 시 null.",
        example = "SUBSTITUTION",
    )
    val errorForm: String?,
    @Schema(description = "학습자 L1 signature 매칭값", example = "VI_CODA_LIQUID_LOSS")
    val l1Signature: String?,
    @Schema(description = "ASR posterior (P1.8). 0.55 미만 시 FE '확신 낮음' 칩. omission/레거시 데이터는 null.")
    val posterior: Double? = null,
) {
    companion object {
        fun from(raw: Map<String, Any?>) = PhonemeResultResponse(
            canonical = raw["canonical"] as? String ?: "",
            realized = raw["realized"] as? String,
            isCorrect = raw["isCorrect"] as? Boolean ?: false,
            syllableIndex = (raw["syllableIndex"] as? Number)?.toInt() ?: 0,
            errorForm = raw["errorForm"] as? String,
            l1Signature = raw["l1Signature"] as? String,
            posterior = (raw["posterior"] as? Number)?.toDouble(),
        )
    }
}

/** WS0 contract — FE/TS의 `ReadingPerformanceNotice`와 1:1 동기화. */
@Schema(description = "발음 진단 안내")
data class NoticeResponse(
    @Schema(description = "안내 유형 키", example = "reading_performance")
    val type: String,
    @Schema(description = "한국어 표시 메시지")
    val message: String,
) {
    companion object {
        fun from(raw: Map<String, Any?>) = NoticeResponse(
            type = raw["type"] as? String ?: "",
            message = raw["message"] as? String ?: "",
        )
    }
}

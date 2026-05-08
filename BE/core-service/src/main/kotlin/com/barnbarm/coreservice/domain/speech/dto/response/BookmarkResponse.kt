package com.barnbarm.coreservice.domain.speech.dto.response

import com.barnbarm.coreservice.domain.user.entity.UserPractice
import com.barnbarm.coreservice.domain.user.entity.UserPracticeFeedback
import io.swagger.v3.oas.annotations.media.Schema
import java.time.LocalDateTime

@Schema(description = "취약 발음 북마크 응답")
data class BookmarkResponse(
    @Schema(description = "북마크 ID", example = "1")
    val id: Long,

    @Schema(description = "원문", example = "밥을")
    val original: String?,

    @Schema(description = "표준 발음", example = "바블")
    val standardPronunciation: String?,

    @Schema(description = "사용자 발음", example = "밥를")
    val userPronunciation: String?,

    @Schema(description = "피드백 목록")
    val feedback: List<FeedbackResponse>,

    @Schema(description = "저장 시각", example = "2025-07-15T10:06:00")
    val createdAt: LocalDateTime,
) {
    companion object {
        fun from(practice: UserPractice) = BookmarkResponse(
            id = practice.id,
            original = practice.originalText,
            standardPronunciation = practice.standardPronunciation,
            userPronunciation = practice.userPronunciation,
            feedback = practice.feedbacks.map { FeedbackResponse.from(it) },
            createdAt = practice.createdAt,
        )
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

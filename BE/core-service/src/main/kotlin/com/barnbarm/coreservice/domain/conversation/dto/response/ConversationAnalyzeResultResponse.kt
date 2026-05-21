package com.barnbarm.coreservice.domain.conversation.dto.response

import com.fasterxml.jackson.annotation.JsonAnyGetter
import com.fasterxml.jackson.annotation.JsonAnySetter
import io.swagger.v3.oas.annotations.media.Schema

/**
 * 회화 분석 결과 폴링 응답 (status = DONE 시).
 *
 * FE는 ``GET /api/ai/v1/conversations/analyze/{jobId}`` 를 폴링하여 이 응답을
 * 받는다. 해당 엔드포인트는 ai-service가 직접 제공하며 core-service를 거치지 않으나,
 * 이 data class는 FE·core-service 양측이 참조할 수 있는 **정식 컨트랙트 문서** 역할을
 * 한다.
 *
 * ## 컨트랙트 (AI/docs/contracts/be-ai-contract.md §conversation-response)
 * - ``status``        — "PENDING" | "DONE" | "ERROR"
 * - ``userAnswer``    — 학습자가 발화한 원문 텍스트
 * - ``contextEvaluation`` — 대화 맥락 평가 ({score, grade, feedback})
 * - ``pronunciationEvaluation`` — 발음 평가 (wordResults 포함, speech 컨트랙트 동일)
 * - ``nextQuestion``  — 튜터가 생성한 다음 질문
 * - ``drills``        — 반복 연습 추천 드릴 목록 (빈 리스트 가능; legacy 응답은 absent)
 *
 * ## drills 필드 명시 이유
 * 기존 구현은 conversation-worker / ai-service 모두 drills 를 암묵적으로 pass-through
 * (자동 통과)하거나 생략했기 때문에 FE와 core-service 간 컨트랙트가 불안정했다.
 * 이 클래스는 drills 를 ``List<ConversationDrillItem>`` 으로 명시함으로써 타입 안전성을
 * 보장한다. ai-service 쪽 Pydantic 모델(``ConversationDrillItem``)과 동일한 camelCase
 * 필드명을 사용한다.
 */
@Schema(description = "회화 분석 결과 응답 (status=DONE)")
data class ConversationAnalyzeResultResponse(
    @Schema(description = "결과 상태", allowableValues = ["PENDING", "DONE", "ERROR"], example = "DONE")
    val status: String,

    @Schema(description = "학습자 발화 원문", example = "두 명이에요.")
    val userAnswer: String? = null,

    @Schema(description = "대화 맥락 평가")
    val contextEvaluation: ContextEvaluationResult? = null,

    @Schema(description = "발음 평가 결과 (speech 컨트랙트와 동일한 wordResults 형식)")
    val pronunciationEvaluation: Map<String, Any?>? = null,

    @Schema(description = "튜터가 생성한 다음 질문", example = "그럼 음료는 뭘로 하시겠어요?")
    val nextQuestion: String? = null,

    @Schema(description = "반복 연습 추천 드릴 목록. 빈 리스트 허용; legacy 응답에서 absent 시 빈 리스트로 처리.")
    val drills: List<ConversationDrillItem> = emptyList(),
) {

    /**
     * 대화 맥락 평가 내부 구조.
     *
     * conversation-worker가 GemmaTutor 결과를 기반으로 채운다.
     * mock-ai-worker의 contextEvaluation 형식과 동일.
     */
    @Schema(description = "대화 맥락 평가 내부 구조")
    data class ContextEvaluationResult(
        @Schema(description = "0–100 점수", example = "85")
        val score: Int,

        @Schema(
            description = "점수 기반 등급 (우수≥90 / 좋음≥70 / 중간≥50 / 나쁨<50)",
            example = "좋음",
        )
        val grade: String,

        @Schema(description = "한국어 피드백 한 줄", example = "문장이 자연스럽고 적절해요!")
        val feedback: String,
    )
}

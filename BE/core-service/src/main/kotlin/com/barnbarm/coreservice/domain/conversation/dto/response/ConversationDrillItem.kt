package com.barnbarm.coreservice.domain.conversation.dto.response

import io.swagger.v3.oas.annotations.media.Schema

/**
 * 회화 분석 결과에 포함되는 드릴(반복 연습) 항목.
 *
 * AI/docs/contracts/be-ai-contract.md §§6 (conversation contract)에 정의된
 * ``DrillItem`` 스키마의 Kotlin 표현. FE는 conversation 분석 결과 폴링 응답
 * (``GET /api/ai/v1/conversations/analyze/{jobId}``) 에서 이 형식의 목록을 받는다.
 *
 * 동일한 wire 이름이 ``BE/speech-worker/app/core/models.DrillPairResponse``와
 * 일치하므로 FE는 speech와 conversation 양쪽에서 동일한 타입으로 드릴을 처리할 수 있다.
 *
 * @property canonical 학습자가 발음해야 하는 목표 음소·음절 (예: "ㄹ")
 * @property realized  학습자가 실제로 발음한 오류 음소 (예: "")
 * @property exampleWords 대조 연습을 위한 단어 목록 (예: ["달", "물", "겨울"])
 */
@Schema(description = "회화 드릴 항목 — 반복 연습이 필요한 발음 대조 쌍")
data class ConversationDrillItem(
    @Schema(description = "목표 음소 또는 음절", example = "ㄹ")
    val canonical: String,

    @Schema(description = "학습자가 실현한 오류 음소 또는 음절", example = "")
    val realized: String,

    @Schema(description = "연습용 예시 단어 목록", example = "[\"달\", \"물\", \"겨울\"]")
    val exampleWords: List<String> = emptyList(),
)

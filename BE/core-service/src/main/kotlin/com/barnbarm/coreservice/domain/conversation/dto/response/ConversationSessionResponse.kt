package com.barnbarm.coreservice.domain.conversation.dto.response

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "회화 세션 생성 응답")
data class ConversationSessionResponse(
    @Schema(description = "회화 세션 ID")
    val sessionId: Long,

    @Schema(description = "첫 번째 질문")
    val question: String,
)

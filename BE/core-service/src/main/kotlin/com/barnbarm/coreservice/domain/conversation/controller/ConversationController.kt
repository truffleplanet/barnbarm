package com.barnbarm.coreservice.domain.conversation.controller

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.conversation.service.ConversationService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController

@Tag(name = "Conversation", description = "회화 연습 API")
@RestController
@RequestMapping("/api/v1/conversations")
class ConversationController(
    private val conversationService: ConversationService,
) {

    @Operation(summary = "회화 세션 생성", description = "카테고리를 전달하여 DB에서 랜덤 질문을 조회하고 Redis 세션을 생성합니다.")
    @PostMapping
    fun createSession(
        @RequestParam category: ConversationCategory,
    ) = conversationService.createSession(category)
}

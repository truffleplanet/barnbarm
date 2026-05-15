package com.barnbarm.coreservice.domain.conversation.service

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.conversation.dto.response.ConversationSessionResponse
import com.barnbarm.coreservice.domain.conversation.repository.ConversationDatasetRepository
import com.barnbarm.coreservice.global.exception.ResourceNotFoundException
import com.fasterxml.jackson.databind.ObjectMapper
import org.slf4j.LoggerFactory
import org.springframework.data.redis.core.StringRedisTemplate
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.util.concurrent.TimeUnit

@Service
class ConversationService(
    private val conversationDatasetRepository: ConversationDatasetRepository,
    private val redisTemplate: StringRedisTemplate,
    private val objectMapper: ObjectMapper,
) {
    companion object {
        private const val SESSION_TTL_SECONDS = 3600L
        private const val SESSION_KEY_PREFIX = "conversation:session:"
        private const val SESSION_COUNTER_KEY = "conversation:session:counter"
    }

    private val log = LoggerFactory.getLogger(ConversationService::class.java)

    @Transactional(readOnly = true)
    fun createSession(category: ConversationCategory): ConversationSessionResponse {
        val dataset = conversationDatasetRepository.findRandomByCategory(category)
            ?: throw ResourceNotFoundException()

        val sessionId = redisTemplate.opsForValue().increment(SESSION_COUNTER_KEY)!!

        // Redis 상태 전이: 세션 생성 시작 (PENDING → ACTIVE)
        log.info(
            "conversation.session.creating sessionId={} category={} ttlSeconds={}",
            sessionId,
            category.name,
            SESSION_TTL_SECONDS,
        )

        val sessionData = objectMapper.writeValueAsString(
            mapOf(
                "sessionId" to sessionId,
                "category" to category.name,
                "messages" to listOf(mapOf("role" to "assistant", "content" to dataset.question)),
            )
        )
        redisTemplate.opsForValue().set(
            "$SESSION_KEY_PREFIX$sessionId",
            sessionData,
            SESSION_TTL_SECONDS,
            TimeUnit.SECONDS,
        )

        log.info(
            "conversation.session.created sessionId={} category={} status=ACTIVE",
            sessionId,
            category.name,
        )

        return ConversationSessionResponse(sessionId = sessionId, question = dataset.question!!)
    }
}

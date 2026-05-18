package com.barnbarm.coreservice.domain.conversation.service

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.conversation.dto.response.ConversationSessionResponse
import com.barnbarm.coreservice.domain.conversation.repository.ConversationDatasetRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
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
    private val userRepository: UserRepository,
    private val redisTemplate: StringRedisTemplate,
    private val objectMapper: ObjectMapper,
) {
    companion object {
        private const val SESSION_TTL_SECONDS = 3600L
        private const val SESSION_KEY_PREFIX = "conversation:session:"
        private const val SESSION_COUNTER_KEY = "conversation:session:counter"
    }

    private val log = LoggerFactory.getLogger(ConversationService::class.java)

    /**
     * 회화 세션을 생성한다.
     *
     * [userId] 가 제공되면 해당 사용자의 [NationalCode] 를 조회해 L1-aware 가중 랜덤
     * 시나리오를 선택한다. userId 가 null(비로그인) 이거나 조회 실패 시 일반 풀에서
     * 랜덤 픽으로 폴백한다. API 응답 모양은 변경 없음.
     */
    @Transactional(readOnly = true)
    fun createSession(category: ConversationCategory, userId: Long?): ConversationSessionResponse {
        val user = userId?.let { id -> userRepository.findById(id).orElse(null) }
        val nationalCode: NationalCode? = user?.nationalCode

        // P3.15 — placement 결과가 있으면 해당 레벨을 시나리오 난이도 가중치로 사용.
        // placement 미완료(null) 사용자에게는 기존 동작(preferredDifficulty=null) 유지.
        val preferredDifficulty: String? = user?.placementLevel?.name

        val dataset = if (nationalCode != null || preferredDifficulty != null) {
            log.debug(
                "conversation.scenario.pick.l1 category={} nationalCode={} difficulty={}",
                category.name,
                nationalCode?.name ?: "NONE",
                preferredDifficulty ?: "NONE",
            )
            conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                category = category,
                preferredL1 = nationalCode?.name,
                preferredDifficulty = preferredDifficulty,
            )
        } else {
            log.debug(
                "conversation.scenario.pick.general category={} (no L1 or difficulty info)",
                category.name,
            )
            conversationDatasetRepository.findRandomByCategory(category)
        } ?: throw ResourceNotFoundException()

        val sessionId = redisTemplate.opsForValue().increment(SESSION_COUNTER_KEY)!!

        // Redis 상태 전이: 세션 생성 시작 (PENDING → ACTIVE)
        log.info(
            "conversation.session.creating sessionId={} category={} nationalCode={} ttlSeconds={}",
            sessionId,
            category.name,
            nationalCode?.name ?: "NONE",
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

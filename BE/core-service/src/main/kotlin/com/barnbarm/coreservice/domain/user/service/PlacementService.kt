package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.user.dto.request.PlacementSubmitRequest
import com.barnbarm.coreservice.domain.user.dto.request.PlacementWordResult
import com.barnbarm.coreservice.domain.user.dto.response.PlacementResultResponse
import com.barnbarm.coreservice.domain.user.dto.response.PlacementStatusResponse
import com.barnbarm.coreservice.domain.user.dto.response.WeakSignatureItem
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.domain.user.util.L1SignatureLabels
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

/**
 * P3.15 — placement test 도메인 서비스.
 *
 * 입력 5~7개 문장 분석 결과를 받아 레벨/약점 시그니처/추천 카테고리를 산출하고,
 * 결과를 User 엔티티에 직접 저장한다. 새로운 음성 처리는 하지 않는다(FE 가 이미
 * 발음 분석 파이프라인을 거쳐 wordResults를 보내 준다).
 *
 * 산출 알고리즘:
 *   레벨 = 단어 정답률
 *       ≥ ADVANCED_THRESHOLD    → ADVANCED
 *       ≥ INTERMEDIATE_THRESHOLD → INTERMEDIATE
 *       그 외                    → BEGINNER
 *   약점 = phonemeResults 중 isCorrect=false 이고 l1Signature 가 있는 항목의
 *          시그니처별 빈도 → TOP {@link MAX_WEAK_SIGNATURES} 개.
 *   추천 카테고리 = 레벨 → category 매핑 ({@link recommendCategory}).
 */
@Service
class PlacementService(
    private val userRepository: UserRepository,
) {

    private val log = LoggerFactory.getLogger(PlacementService::class.java)

    companion object {
        const val MIN_ATTEMPTS = 3
        const val MAX_ATTEMPTS = 10
        const val MAX_WEAK_SIGNATURES = 3

        /** 단어 정답률 ≥ 0.85 면 ADVANCED. */
        const val ADVANCED_THRESHOLD = 0.85

        /** 단어 정답률 ≥ 0.6 면 INTERMEDIATE. */
        const val INTERMEDIATE_THRESHOLD = 0.6
    }

    /**
     * 결과를 받아 User 에 저장하고 즉시 응답을 돌려준다.
     *
     * 예외:
     *   - userId 없으면 USER_NOT_FOUND
     *   - attempts.size 가 [MIN_ATTEMPTS, MAX_ATTEMPTS] 범위 밖이면 INVALID_INPUT
     *   - 같은 sentenceId 가 중복으로 들어오면 INVALID_INPUT
     *   - wordResults 가 전부 비어 있으면 INVALID_INPUT (산출 불가)
     */
    @Transactional
    fun submit(userId: Long, request: PlacementSubmitRequest): PlacementResultResponse {
        validate(request)

        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

        val allWords: List<PlacementWordResult> = request.attempts.flatMap { it.wordResults }
        if (allWords.isEmpty()) {
            log.warn("placement.submit invalid: empty wordResults userId={}", userId)
            throw BusinessException(ErrorCode.INVALID_INPUT)
        }

        val level = computeLevel(allWords)
        val weakSignatures = computeWeakSignatures(allWords)

        user.applyPlacement(level = level, weakSignatures = weakSignatures.map { it.l1Signature })

        log.info(
            "placement.submit done userId={} level={} weakCount={} attempts={}",
            userId,
            level,
            weakSignatures.size,
            request.attempts.size,
        )

        return PlacementResultResponse(
            level = level,
            weakSignatures = weakSignatures,
            recommendedStartCategory = recommendCategory(level).label,
            completedAt = (user.placementCompletedAt ?: throw BusinessException(ErrorCode.INTERNAL_SERVER_ERROR)).toString(),
        )
    }

    /**
     * 현재 placement 상태 조회. 미완료여도 200 + placementCompleted=false 응답.
     */
    @Transactional(readOnly = true)
    fun getStatus(userId: Long): PlacementStatusResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

        if (!user.placementCompleted) {
            return PlacementStatusResponse(placementCompleted = false)
        }

        val level = user.placementLevel
            ?: return PlacementStatusResponse(placementCompleted = false)
        val keys = user.placementWeakSignatures ?: emptyList()
        val items = keys.map {
            WeakSignatureItem(
                l1Signature = it,
                label = L1SignatureLabels.resolve(it) ?: it,
                // 저장된 키 배열에는 빈도 정보가 없다(원본 분석은 휘발됨).
                // count 는 placement 단계에서 의미가 없으므로 0 으로 노출.
                count = 0L,
            )
        }
        return PlacementStatusResponse(
            placementCompleted = true,
            level = level,
            weakSignatures = items,
            recommendedStartCategory = recommendCategory(level).label,
            completedAt = user.placementCompletedAt?.toString(),
        )
    }

    /** 단어 정답률 → Difficulty. 동률은 더 높은 등급으로 올린다(>=). */
    fun computeLevel(words: List<PlacementWordResult>): Difficulty {
        if (words.isEmpty()) return Difficulty.BEGINNER
        val correctRatio = words.count { it.isCorrect }.toDouble() / words.size
        return when {
            correctRatio >= ADVANCED_THRESHOLD -> Difficulty.ADVANCED
            correctRatio >= INTERMEDIATE_THRESHOLD -> Difficulty.INTERMEDIATE
            else -> Difficulty.BEGINNER
        }
    }

    /**
     * TOP {@link MAX_WEAK_SIGNATURES} 약점 시그니처를 빈도 내림차순으로 추출한다.
     * 한국어 라벨 lookup 까지 같이 채워서 FE 가 별도 매핑 없이 노출할 수 있게 한다.
     * 동률 시 알파벳 순(determinism).
     */
    fun computeWeakSignatures(words: List<PlacementWordResult>): List<WeakSignatureItem> {
        val counts: Map<String, Long> = words
            .asSequence()
            .flatMap { (it.phonemeResults ?: emptyList()).asSequence() }
            .filter { !it.isCorrect }
            .mapNotNull { it.l1Signature }
            .filter { it.isNotBlank() }
            .groupingBy { it }
            .eachCount()
            .mapValues { it.value.toLong() }

        return counts.entries
            .sortedWith(compareByDescending<Map.Entry<String, Long>> { it.value }.thenBy { it.key })
            .take(MAX_WEAK_SIGNATURES)
            .map { (key, cnt) ->
                WeakSignatureItem(
                    l1Signature = key,
                    label = L1SignatureLabels.resolve(key) ?: key,
                    count = cnt,
                )
            }
    }

    /**
     * 레벨별 시작 카테고리 매핑.
     * BEGINNER     — 소비(SHOPPING):    가장 자주 쓰는 일상 상호작용, 짧은 발화
     * INTERMEDIATE — 교통(TRANSPORTATION): 길/방향 표현, 중간 길이의 격식 어휘
     * ADVANCED     — 직장/학교(WORK_AND_SCHOOL): 한자어/복문이 많음
     */
    fun recommendCategory(level: Difficulty): ConversationCategory = when (level) {
        Difficulty.BEGINNER -> ConversationCategory.SHOPPING
        Difficulty.INTERMEDIATE -> ConversationCategory.TRANSPORTATION
        Difficulty.ADVANCED -> ConversationCategory.WORK_AND_SCHOOL
    }

    private fun validate(request: PlacementSubmitRequest) {
        val size = request.attempts.size
        if (size < MIN_ATTEMPTS || size > MAX_ATTEMPTS) {
            throw BusinessException(ErrorCode.INVALID_INPUT)
        }
        val ids = request.attempts.map { it.sentenceId }
        if (ids.toSet().size != ids.size) {
            throw BusinessException(ErrorCode.INVALID_INPUT)
        }
    }
}

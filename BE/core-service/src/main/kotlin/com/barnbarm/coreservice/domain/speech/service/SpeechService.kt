package com.barnbarm.coreservice.domain.speech.service

import com.barnbarm.coreservice.domain.speech.dto.request.NoticeItem
import com.barnbarm.coreservice.domain.speech.dto.request.PhonemeResultItem
import com.barnbarm.coreservice.domain.speech.dto.request.RetryAttemptRequest
import com.barnbarm.coreservice.domain.speech.dto.request.SaveBookmarkRequest
import com.barnbarm.coreservice.domain.speech.dto.response.BookmarkResponse
import java.time.LocalDateTime
import com.barnbarm.coreservice.domain.user.entity.UserPractice
import com.barnbarm.coreservice.domain.user.entity.UserPracticeFeedback
import com.barnbarm.coreservice.domain.user.repository.UserPracticeRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import io.micrometer.core.instrument.Counter
import io.micrometer.core.instrument.MeterRegistry
import io.micrometer.core.instrument.Timer
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class SpeechService(
    private val userRepository: UserRepository,
    private val userPracticeRepository: UserPracticeRepository,
    private val meterRegistry: MeterRegistry,
) {

    private val log = LoggerFactory.getLogger(SpeechService::class.java)

    // ── Prometheus 메트릭 ────────────────────────────────────────────────────
    // saveBookmark 지연 타이머 — Spring이 seconds 단위 histogram으로 노출
    private val saveBookmarkTimer: Timer = Timer.builder("bareun_core_save_bookmark_duration_seconds")
        .description("Wall-clock duration of SpeechService.saveBookmark")
        .register(meterRegistry)

    // 북마크 결과 카운터 — result: ok | error | duplicate
    private val bookmarkOkCounter: Counter = Counter.builder("bareun_core_bookmark_total")
        .tag("result", "ok")
        .description("Total saveBookmark calls by result")
        .register(meterRegistry)
    private val bookmarkErrorCounter: Counter = Counter.builder("bareun_core_bookmark_total")
        .tag("result", "error")
        .description("Total saveBookmark calls by result")
        .register(meterRegistry)
    private val bookmarkDuplicateCounter: Counter = Counter.builder("bareun_core_bookmark_total")
        .tag("result", "duplicate")
        .description("Total saveBookmark calls by result")
        .register(meterRegistry)
    // ─────────────────────────────────────────────────────────────────────────

    @Transactional
    fun saveBookmark(userId: Long, request: SaveBookmarkRequest) {
        val feedbackCount = request.feedback.size
        log.info(
            "saveBookmark.start userId={} feedbackCount={}",
            userId,
            feedbackCount,
        )

        saveBookmarkTimer.record<Unit> {
            try {
                val user = userRepository.findById(userId)
                    .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

                val practice = UserPractice(
                    user = user,
                    originalText = request.original,
                    standardPronunciation = request.standardPronunciation,
                    userPronunciation = request.userPronunciation,
                    // WS4 — phoneme-level 결과 + recognizedText + notice를 jsonb로 통째 보관.
                    // 새 필드 중 하나라도 들어왔으면 Map을 만들어 컬럼에 저장한다.
                    feedbackJson = buildFeedbackJson(request),
                    // Track 2 (2026-05-19) — surface_policy A/B 버킷 라벨.
                    // speech-worker가 SpeechResponse.abBucket으로 내려준 값을
                    // ai-service가 그대로 echo back. null = legacy / pre-rollout.
                    abBucket = request.abBucket,
                )

                request.feedback.forEach { item ->
                    practice.feedbacks.add(
                        UserPracticeFeedback(
                            practice = practice,
                            pronunciationType = item.type,
                            content = item.content,
                        )
                    )
                }

                val saved = userPracticeRepository.save(practice)
                log.info(
                    "saveBookmark.done userId={} userPracticeId={}",
                    userId,
                    saved.id,
                )
                bookmarkOkCounter.increment()
            } catch (e: BusinessException) {
                // 중복/권한 등 비즈니스 예외는 duplicate 카운터
                bookmarkDuplicateCounter.increment()
                log.warn(
                    "saveBookmark.business_error userId={} code={}",
                    userId,
                    e.message,
                )
                throw e
            } catch (e: Exception) {
                bookmarkErrorCounter.increment()
                log.error(
                    "saveBookmark.failed userId={} reason={}",
                    userId,
                    e.message,
                    e,
                )
                throw e
            }
        }
    }

    @Transactional(readOnly = true)
    fun getBookmarks(userId: Long): List<BookmarkResponse> =
        userPracticeRepository.findAllByUserId(userId).map { BookmarkResponse.from(it) }

    /**
     * P2.11 — 기존 북마크에 retry 결과를 기록한다.
     * 1. 현재 `userPronunciation`을 `previousUserPronunciation`으로 백업
     * 2. 새 `userPronunciation`, `feedbackJson`(phoneme/recognized/notice)로 교체
     * 3. 기존 feedback 행 전부 제거하고 새 feedback으로 재구성 (orphanRemoval=true)
     * 4. `attemptCount++`, `lastAttemptedAt = now()`
     * 5. 갱신된 BookmarkResponse 반환 — FE 비교 뷰가 previousUserPronunciation을 활용
     */
    @Transactional
    fun recordRetryAttempt(
        userId: Long,
        bookmarkId: Long,
        request: RetryAttemptRequest,
    ): BookmarkResponse {
        val practice = userPracticeRepository.findById(bookmarkId)
            .orElseThrow { BusinessException(ErrorCode.RESOURCE_NOT_FOUND) }
        if (practice.user.id != userId) throw BusinessException(ErrorCode.FORBIDDEN)

        practice.previousUserPronunciation = practice.userPronunciation
        practice.userPronunciation = request.userPronunciation
        practice.feedbackJson = buildFeedbackJsonFromRetry(request)
        practice.attemptCount += 1
        practice.lastAttemptedAt = LocalDateTime.now()
        // Track 2 — retry는 동일 사용자라도 새 split 결과를 받을 수 있으므로
        // (예: A/B 활성-비활성 토글) 마지막 시도 기준으로 덮어쓴다. null이 들어오면
        // (legacy client) 그대로 null로 두어 분석 시 제외되도록 한다.
        practice.abBucket = request.abBucket

        practice.feedbacks.clear()
        request.feedback.forEach { item ->
            practice.feedbacks.add(
                UserPracticeFeedback(
                    practice = practice,
                    pronunciationType = item.type,
                    content = item.content,
                )
            )
        }

        log.info(
            "recordRetryAttempt.done userId={} bookmarkId={} attemptCount={}",
            userId,
            bookmarkId,
            practice.attemptCount,
        )
        return BookmarkResponse.from(practice)
    }

    private fun buildFeedbackJsonFromRetry(request: RetryAttemptRequest): Map<String, Any?>? {
        val phonemeResults = request.phonemeResults
        val recognizedText = request.recognizedText
        val notice = request.notice
        if (phonemeResults == null && recognizedText == null && notice == null) {
            return null
        }
        val payload = mutableMapOf<String, Any?>()
        if (phonemeResults != null) payload["phonemeResults"] = phonemeResults.map { it.toMap() }
        if (recognizedText != null) payload["recognizedText"] = recognizedText
        if (notice != null) payload["notice"] = notice.toMap()
        return payload
    }

    @Transactional
    fun deleteBookmark(userId: Long, bookmarkId: Long) {
        val practice = userPracticeRepository.findById(bookmarkId)
            .orElseThrow { BusinessException(ErrorCode.RESOURCE_NOT_FOUND) }
        if (practice.user.id != userId) throw BusinessException(ErrorCode.FORBIDDEN)
        userPracticeRepository.delete(practice)
    }

    /**
     * SaveBookmarkRequest의 phoneme-level 필드가 전부 null이면 jsonb에 NULL을
     * 그대로 두어 레거시 행과 구분되지 않게 한다. 하나라도 값이 있으면 FE/TS
     * `PronunciationResultItem`과 동일한 키 구조의 Map으로 직렬화.
     */
    private fun buildFeedbackJson(request: SaveBookmarkRequest): Map<String, Any?>? {
        val phonemeResults = request.phonemeResults
        val recognizedText = request.recognizedText
        val notice = request.notice
        if (phonemeResults == null && recognizedText == null && notice == null) {
            return null
        }
        val payload = mutableMapOf<String, Any?>()
        if (phonemeResults != null) payload["phonemeResults"] = phonemeResults.map { it.toMap() }
        if (recognizedText != null) payload["recognizedText"] = recognizedText
        if (notice != null) payload["notice"] = notice.toMap()
        return payload
    }
}

private fun PhonemeResultItem.toMap(): Map<String, Any?> = mapOf(
    "canonical" to canonical,
    "realized" to realized,
    "isCorrect" to isCorrect,
    "syllableIndex" to syllableIndex,
    "errorForm" to errorForm,
    "l1Signature" to l1Signature,
    "posterior" to posterior,
)

private fun NoticeItem.toMap(): Map<String, Any?> = mapOf(
    "type" to type,
    "message" to message,
)

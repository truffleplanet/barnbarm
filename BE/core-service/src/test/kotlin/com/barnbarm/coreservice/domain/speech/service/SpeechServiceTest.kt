package com.barnbarm.coreservice.domain.speech.service

import com.barnbarm.coreservice.domain.speech.dto.request.FeedbackItem
import com.barnbarm.coreservice.domain.speech.dto.request.RetryAttemptRequest
import com.barnbarm.coreservice.domain.speech.dto.request.SaveBookmarkRequest
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.entity.UserPractice
import com.barnbarm.coreservice.domain.user.repository.UserPracticeRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import io.micrometer.core.instrument.simple.SimpleMeterRegistry
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.ArgumentCaptor
import org.mockito.ArgumentMatchers.any
import org.mockito.Mock
import org.mockito.Mockito.verify
import org.mockito.Mockito.`when`
import org.mockito.junit.jupiter.MockitoExtension
import java.util.Optional

/**
 * Track 2 (2026-05-19) — UserPractice.abBucket plumbing tests.
 *
 * Verifies that SaveBookmarkRequest.abBucket / RetryAttemptRequest.abBucket
 * are persisted on the corresponding UserPractice entity so the analysis
 * script (BE/speech-worker/scripts/ab_report.py) can join the bucket
 * label to bookmark events.
 *
 * Pre-rollout / legacy clients omit abBucket → field stays null →
 * partial index ``idx_user_practices_ab_bucket`` skips the row.
 */
@ExtendWith(MockitoExtension::class)
class SpeechServiceTest {

    @Mock private lateinit var userRepository: UserRepository
    @Mock private lateinit var userPracticeRepository: UserPracticeRepository

    private lateinit var service: SpeechService

    @BeforeEach
    fun setUp() {
        service = SpeechService(userRepository, userPracticeRepository, SimpleMeterRegistry())
    }

    private fun makeUser(id: Long = 1L): User {
        val user = User(
            email = "test@bareun.test",
            password = "x",
            nickname = "테스터",
            imageUrl = "https://example/img.png",
        )
        // BaseEntity.id is set by JPA; tests inject via reflection.
        val idField = user.javaClass.superclass.getDeclaredField("id")
        idField.isAccessible = true
        idField.set(user, id)
        return user
    }

    @Test
    fun `saveBookmark이 SaveBookmarkRequest_abBucket을 UserPractice에 저장한다`() {
        val user = makeUser()
        `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
        // SpeechService logs saved.id — stub save() to echo the entity back
        // (id stays null which is fine for the log line; JPA assigns it IRL).
        `when`(userPracticeRepository.save(any(UserPractice::class.java)))
            .thenAnswer { it.arguments[0] as UserPractice }

        val request = SaveBookmarkRequest(
            original = "안녕하세요",
            standardPronunciation = "안녕하세요",
            userPronunciation = "안녕하세여",
            feedback = listOf(FeedbackItem(type = "TIP", content = "ㅔ 길이 조심")),
            abBucket = "A",
        )

        service.saveBookmark(1L, request)

        val captor = ArgumentCaptor.forClass(UserPractice::class.java)
        verify(userPracticeRepository).save(captor.capture())
        assertEquals("A", captor.value.abBucket)
    }

    @Test
    fun `saveBookmark이 abBucket이 없으면 null로 저장한다 (legacy client)`() {
        val user = makeUser()
        `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
        `when`(userPracticeRepository.save(any(UserPractice::class.java)))
            .thenAnswer { it.arguments[0] as UserPractice }

        val request = SaveBookmarkRequest(
            original = "안녕",
            standardPronunciation = "안녕",
            userPronunciation = "안녕",
            feedback = emptyList(),
            // abBucket omitted — defaults to null
        )

        service.saveBookmark(1L, request)

        val captor = ArgumentCaptor.forClass(UserPractice::class.java)
        verify(userPracticeRepository).save(captor.capture())
        assertNull(captor.value.abBucket)
    }

    @Test
    fun `recordRetryAttempt가 RetryAttemptRequest_abBucket으로 덮어쓴다`() {
        val user = makeUser()
        val practice = UserPractice(
            user = user,
            originalText = "안녕하세요",
            standardPronunciation = "안녕하세요",
            userPronunciation = "안녕하세여",
            abBucket = "A",
        )
        `when`(userPracticeRepository.findById(10L)).thenReturn(Optional.of(practice))

        val retry = RetryAttemptRequest(
            userPronunciation = "안녕하세요",
            feedback = emptyList(),
            abBucket = "B",
        )

        service.recordRetryAttempt(userId = 1L, bookmarkId = 10L, request = retry)

        assertEquals("B", practice.abBucket)
        assertEquals(2, practice.attemptCount)
    }

    @Test
    fun `recordRetryAttempt가 abBucket이 null이면 null로 덮어쓴다`() {
        val user = makeUser()
        val practice = UserPractice(
            user = user,
            originalText = "안녕",
            standardPronunciation = "안녕",
            userPronunciation = "안녕",
            abBucket = "A",
        )
        `when`(userPracticeRepository.findById(11L)).thenReturn(Optional.of(practice))

        val retry = RetryAttemptRequest(
            userPronunciation = "안녕!",
            feedback = emptyList(),
            // abBucket omitted — legacy client overwriting after rollback
        )

        service.recordRetryAttempt(userId = 1L, bookmarkId = 11L, request = retry)

        assertNull(practice.abBucket)
    }
}

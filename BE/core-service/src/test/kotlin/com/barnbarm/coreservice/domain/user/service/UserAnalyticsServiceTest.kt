package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.repository.DailyActivityProjection
import com.barnbarm.coreservice.domain.user.repository.UserAnalyticsRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.domain.user.repository.WeakProcessProjection
import com.barnbarm.coreservice.domain.user.repository.WeakSignatureProjection
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.Mock
import org.mockito.Mockito.`when`
import org.mockito.junit.jupiter.MockitoExtension
import org.mockito.kotlin.any
import org.mockito.kotlin.eq
import java.time.LocalDate
import java.time.LocalDateTime
import java.util.Optional

@ExtendWith(MockitoExtension::class)
@DisplayName("UserAnalyticsService 테스트")
class UserAnalyticsServiceTest {

    @Mock private lateinit var userRepository: UserRepository
    @Mock private lateinit var analyticsRepository: UserAnalyticsRepository

    private lateinit var service: UserAnalyticsService

    @BeforeEach
    fun setUp() {
        service = UserAnalyticsService(userRepository, analyticsRepository)
    }

    private fun createUser(nickname: String = "tester", streak: Int = 0) = User(
        email = "test@test.com",
        password = "password",
        nickname = nickname,
        imageUrl = "default.png",
        attendanceStreak = streak,
    )

    /** Projection 인터페이스 구현 — Mockito 가 인터페이스를 반환할 수 있도록 in-line 구현 사용. */
    private fun processProjection(type: String, cnt: Long) = object : WeakProcessProjection {
        override fun getType() = type
        override fun getCnt() = cnt
    }

    private fun signatureProjection(signature: String, cnt: Long) = object : WeakSignatureProjection {
        override fun getSignature() = signature
        override fun getCnt() = cnt
    }

    private fun activityProjection(day: LocalDate, cnt: Long) = object : DailyActivityProjection {
        override fun getDay(): java.sql.Date = java.sql.Date.valueOf(day)
        override fun getCnt() = cnt
    }

    @Nested
    @DisplayName("getAnalytics")
    inner class GetAnalyticsTest {

        @Test
        fun `존재하지 않는 유저면 USER_NOT_FOUND 예외가 발생한다`() {
            `when`(userRepository.findById(1L)).thenReturn(Optional.empty())

            val exception = assertThrows<BusinessException> {
                service.getAnalytics(1L)
            }
            assertEquals(ErrorCode.USER_NOT_FOUND, exception.baseCode)
        }

        @Test
        fun `정상 케이스 - 모든 집계 결과가 응답에 매핑된다`() {
            val user = createUser(nickname = "베트남이", streak = 5)
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            `when`(analyticsRepository.countPracticesByUserId(1L)).thenReturn(42L)
            `when`(analyticsRepository.countBookmarksByUserId(1L)).thenReturn(18L)
            `when`(analyticsRepository.findTopPhonologicalProcesses(eq(1L), eq(UserAnalyticsService.WEAK_PROCESS_LIMIT)))
                .thenReturn(
                    listOf(
                        processProjection("비음화", 18L),
                        processProjection("ㄹ 발음", 12L),
                    )
                )
            `when`(analyticsRepository.findTopL1Signatures(eq(1L), eq(UserAnalyticsService.WEAK_SIGNATURE_LIMIT)))
                .thenReturn(
                    listOf(
                        signatureProjection("VI_CODA_LIQUID_LOSS", 24L),
                        signatureProjection("VI_TENSE_CONSONANT_FAILURE", 11L),
                        // 라벨 lookup 에 없는 signature — 키를 그대로 라벨로 노출해야 함
                        signatureProjection("UNKNOWN_SIG", 3L),
                    )
                )
            `when`(analyticsRepository.findDailyActivitySince(eq(1L), any<LocalDateTime>()))
                .thenReturn(
                    listOf(
                        activityProjection(LocalDate.now().minusDays(6), 1L),
                        activityProjection(LocalDate.now().minusDays(2), 3L),
                        activityProjection(LocalDate.now(), 2L),
                    )
                )
            `when`(analyticsRepository.findAverageAccuracySince(eq(1L), any<LocalDateTime>()))
                .thenReturn(0.78)

            val result = service.getAnalytics(1L)

            assertEquals(42L, result.totalPractices)
            assertEquals(18L, result.totalBookmarks)
            assertEquals(5, result.attendanceStreak)
            assertEquals("베트남이", result.nickname)

            assertEquals(2, result.weakPhonologicalProcesses.size)
            assertEquals("비음화", result.weakPhonologicalProcesses[0].type)
            assertEquals(18L, result.weakPhonologicalProcesses[0].count)

            assertEquals(3, result.weakL1Signatures.size)
            assertEquals("VI_CODA_LIQUID_LOSS", result.weakL1Signatures[0].l1Signature)
            assertEquals("종성 ㄹ", result.weakL1Signatures[0].label)
            assertEquals(24L, result.weakL1Signatures[0].count)
            assertEquals("경음 발음", result.weakL1Signatures[1].label)
            // unknown signature 는 키를 그대로 노출
            assertEquals("UNKNOWN_SIG", result.weakL1Signatures[2].label)

            // 0-fill 검증 — 7일 길이 + 활동 없는 날은 0
            assertEquals(7, result.recentActivity.size)
            assertEquals(LocalDate.now().minusDays(6), result.recentActivity.first().date)
            assertEquals(LocalDate.now(), result.recentActivity.last().date)
            assertEquals(1L, result.recentActivity[0].count) // 6일 전 = 1회
            assertEquals(0L, result.recentActivity[1].count) // 5일 전 = 0회 (fill)
            assertEquals(3L, result.recentActivity[4].count) // 2일 전 = 3회
            assertEquals(2L, result.recentActivity[6].count) // 오늘 = 2회

            assertNotNull(result.accuracyTrend)
            assertEquals(0.78, result.accuracyTrend?.last7Days)
            assertEquals(0.78, result.accuracyTrend?.last30Days)
        }

        @Test
        fun `데이터 없는 신규 사용자 - 빈 리스트와 null accuracyTrend를 반환한다`() {
            val user = createUser(streak = 0)
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(analyticsRepository.countPracticesByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.countBookmarksByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.findTopPhonologicalProcesses(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findTopL1Signatures(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findDailyActivitySince(eq(1L), any<LocalDateTime>())).thenReturn(emptyList())
            `when`(analyticsRepository.findAverageAccuracySince(eq(1L), any<LocalDateTime>())).thenReturn(null)

            val result = service.getAnalytics(1L)

            assertEquals(0L, result.totalPractices)
            assertEquals(0L, result.totalBookmarks)
            assertEquals(0, result.attendanceStreak)
            assertTrue(result.weakPhonologicalProcesses.isEmpty())
            assertTrue(result.weakL1Signatures.isEmpty())
            // 7일 모두 0 으로 채워져야 함
            assertEquals(7, result.recentActivity.size)
            assertTrue(result.recentActivity.all { it.count == 0L })
            assertNull(result.accuracyTrend)
        }

        @Test
        fun `accuracy가 부분만 있을 때 - 한쪽이 null이어도 trend 노출`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(analyticsRepository.countPracticesByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.countBookmarksByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.findTopPhonologicalProcesses(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findTopL1Signatures(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findDailyActivitySince(eq(1L), any<LocalDateTime>())).thenReturn(emptyList())
            // 7일 평균은 null (데이터 없음), 30일은 있음
            `when`(analyticsRepository.findAverageAccuracySince(eq(1L), any<LocalDateTime>()))
                .thenReturn(null, 0.65)

            val result = service.getAnalytics(1L)

            assertNotNull(result.accuracyTrend)
            assertNull(result.accuracyTrend?.last7Days)
            assertEquals(0.65, result.accuracyTrend?.last30Days)
        }

        @Test
        fun `accuracy가 NaN이면 null로 정규화된다`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(analyticsRepository.countPracticesByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.countBookmarksByUserId(1L)).thenReturn(0L)
            `when`(analyticsRepository.findTopPhonologicalProcesses(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findTopL1Signatures(eq(1L), any())).thenReturn(emptyList())
            `when`(analyticsRepository.findDailyActivitySince(eq(1L), any<LocalDateTime>())).thenReturn(emptyList())
            `when`(analyticsRepository.findAverageAccuracySince(eq(1L), any<LocalDateTime>()))
                .thenReturn(Double.NaN)

            val result = service.getAnalytics(1L)

            // 둘 다 NaN 으로 정규화되어 null 둘이 되므로 trend 자체가 null
            assertNull(result.accuracyTrend)
        }
    }
}

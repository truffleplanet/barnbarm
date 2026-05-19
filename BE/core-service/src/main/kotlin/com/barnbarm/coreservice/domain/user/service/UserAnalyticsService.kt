package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.user.dto.response.AccuracyTrend
import com.barnbarm.coreservice.domain.user.dto.response.DailyActivityItem
import com.barnbarm.coreservice.domain.user.dto.response.UserAnalyticsResponse
import com.barnbarm.coreservice.domain.user.dto.response.WeakProcessItem
import com.barnbarm.coreservice.domain.user.dto.response.WeakSignatureItem
import com.barnbarm.coreservice.domain.user.repository.UserAnalyticsRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.domain.user.util.L1SignatureLabels
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate
import java.time.ZoneId

@Service
class UserAnalyticsService(
    private val userRepository: UserRepository,
    private val analyticsRepository: UserAnalyticsRepository,
) {

    companion object {
        const val WEAK_PROCESS_LIMIT = 5
        const val WEAK_SIGNATURE_LIMIT = 5
        const val RECENT_ACTIVITY_DAYS = 7
        const val ACCURACY_WINDOW_7 = 7L
        const val ACCURACY_WINDOW_30 = 30L
    }

    /**
     * 학습 분석 응답을 한 번의 호출로 종합 집계한다. 6개의 read-only 쿼리가
     * 각자 독립적으로 동작하므로 트랜잭션은 readOnly 로만 둔다.
     */
    @Transactional(readOnly = true)
    fun getAnalytics(userId: Long): UserAnalyticsResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

        val totalPractices = analyticsRepository.countPracticesByUserId(userId)
        val totalBookmarks = analyticsRepository.countBookmarksByUserId(userId)

        val weakProcesses = analyticsRepository
            .findTopPhonologicalProcesses(userId, WEAK_PROCESS_LIMIT)
            .map { WeakProcessItem(type = it.getType(), count = it.getCnt()) }

        val weakSignatures = analyticsRepository
            .findTopL1Signatures(userId, WEAK_SIGNATURE_LIMIT)
            .map {
                val key = it.getSignature()
                WeakSignatureItem(
                    l1Signature = key,
                    label = L1SignatureLabels.resolve(key) ?: key,
                    count = it.getCnt(),
                )
            }

        val recentActivity = buildRecentActivity(userId, RECENT_ACTIVITY_DAYS)

        val accuracyTrend = buildAccuracyTrend(userId)

        return UserAnalyticsResponse(
            totalPractices = totalPractices,
            totalBookmarks = totalBookmarks,
            attendanceStreak = user.attendanceStreak,
            nickname = user.nickname,
            weakPhonologicalProcesses = weakProcesses,
            weakL1Signatures = weakSignatures,
            recentActivity = recentActivity,
            accuracyTrend = accuracyTrend,
        )
    }

    /**
     * 최근 ``days`` 일에 대해 (오늘 포함, 과거 일로 정렬) 0-fill 한 일별 활동을 만든다.
     * DB 가 활동 있는 날만 row 를 돌려주므로 map 으로 보강.
     */
    private fun buildRecentActivity(userId: Long, days: Int): List<DailyActivityItem> {
        val today = LocalDate.now(ZoneId.systemDefault())
        val since = today.minusDays((days - 1).toLong()).atStartOfDay()

        val rawByDate = analyticsRepository
            .findDailyActivitySince(userId, since)
            .associate { it.getDay().toLocalDate() to it.getCnt() }

        return (0 until days).map { offset ->
            val day = today.minusDays((days - 1 - offset).toLong())
            DailyActivityItem(date = day, count = rawByDate[day] ?: 0L)
        }
    }

    private fun buildAccuracyTrend(userId: Long): AccuracyTrend? {
        val today = LocalDate.now(ZoneId.systemDefault())

        val avg7 = safeAverageAccuracy(
            analyticsRepository.findAverageAccuracySince(userId, today.minusDays(ACCURACY_WINDOW_7).atStartOfDay()),
        )
        val avg30 = safeAverageAccuracy(
            analyticsRepository.findAverageAccuracySince(userId, today.minusDays(ACCURACY_WINDOW_30).atStartOfDay()),
        )

        // 둘 다 null 이면 trend 자체를 노출하지 않아 FE 가 "데이터 부족" 처리.
        if (avg7 == null && avg30 == null) return null
        return AccuracyTrend(last7Days = avg7, last30Days = avg30)
    }

    private fun safeAverageAccuracy(raw: Double?): Double? {
        if (raw == null) return null
        if (raw.isNaN() || raw.isInfinite()) return null
        return raw.coerceIn(0.0, 1.0)
    }
}

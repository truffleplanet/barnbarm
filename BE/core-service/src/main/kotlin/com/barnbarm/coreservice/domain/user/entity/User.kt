package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.common.UserRole
import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*
import org.hibernate.annotations.JdbcTypeCode
import org.hibernate.type.SqlTypes
import java.time.LocalDateTime

@Entity
@Table(name = "users")
class User(

    @Column(nullable = false, unique = true)
    val email: String,

    @Column(nullable = false)
    var password: String,

    @Column(nullable = false)
    var nickname: String,

    @Column(name = "image_url")
    var imageUrl: String,

    @Column(name = "profile_image_slots", nullable = false)
    var profileImageSlots: Int = 1,

    @Enumerated(EnumType.STRING)
    @Column(name = "national_code")
    var nationalCode: NationalCode? = null,

    @Column(name = "attendance_streak", nullable = false)
    var attendanceStreak: Int = 0,

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    val role: UserRole = UserRole.USER,

    @Column(name = "is_active", nullable = false)
    var isActive: Boolean = true,

    // ── P3.15 placement test 칼럼 ──────────────────────────────────────────────
    /**
     * 진단(placement) 완료 여부. 기본 false — 신규 가입자는 처음 들어왔을 때 false 이다.
     * FE 가 초기 진입 시 redirect 여부를 결정하는 single source of truth.
     */
    @Column(name = "placement_completed", nullable = false)
    var placementCompleted: Boolean = false,

    /**
     * 진단 결과 산출된 레벨 ({@link Difficulty}). 미완료 사용자는 null.
     * 같은 enum 을 ConversationDataset.difficulty 와 공유한다.
     */
    @Enumerated(EnumType.STRING)
    @Column(name = "placement_level")
    var placementLevel: Difficulty? = null,

    /**
     * 진단으로 산출된 약점 L1 signature 키 배열 (TOP 3, 빈도 내림차순).
     * 미완료 또는 약점 없음(전부 정답) 시 null. 값은 {@code L1SignatureLabels} 에
     * 존재하는 키들 + 알 수 없는 키도 포함될 수 있다(FE 가 fallback 라벨로 처리).
     */
    @Column(name = "placement_weak_signatures", columnDefinition = "jsonb")
    @JdbcTypeCode(SqlTypes.JSON)
    var placementWeakSignatures: List<String>? = null,

    /** 진단 완료 시각. 재진단 cooldown / 분석 용 메타데이터. */
    @Column(name = "placement_completed_at")
    var placementCompletedAt: LocalDateTime? = null,
    // ─────────────────────────────────────────────────────────────────────────

) : BaseEntity() {

    fun recordAttendance() {
        attendanceStreak++
        val earned = when {
            attendanceStreak >= 7 -> 3
            attendanceStreak >= 5 -> 2
            else -> 1
        }
        if (earned > profileImageSlots) profileImageSlots = earned
    }

    fun resetStreak() {
        attendanceStreak = 0
    }

    /**
     * P3.15 — 진단 결과를 적용한다. 멱등(idempotent): 재진단 시에는 동일 메서드를
     * 다시 호출하면 마지막 결과로 덮어쓴다. ``weakSignatures`` 가 비어 있으면
     * null 로 저장해 jsonb 컬럼이 "[]" 로 채워지는 걸 막는다.
     */
    fun applyPlacement(level: Difficulty, weakSignatures: List<String>) {
        placementCompleted = true
        placementLevel = level
        placementWeakSignatures = weakSignatures.ifEmpty { null }
        placementCompletedAt = LocalDateTime.now()
    }
}
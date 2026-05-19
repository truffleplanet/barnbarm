package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*
import org.hibernate.annotations.JdbcTypeCode
import org.hibernate.type.SqlTypes
import java.time.LocalDateTime

/**
 * WS4 — `feedbackJson` 컬럼에 ai-service가 보낸 phoneme-level 결과(WordPronunciationResult
 * 배열 또는 원본 응답 dict)를 jsonb로 통째 보관한다. WS7에서 통계용 자식 엔티티
 * ``user_practice_phonemes``로 정규화할 때까지는 이 단일 컬럼이 SoT.
 *
 * Hibernate 6의 ``@JdbcTypeCode(SqlTypes.JSON)``로 ``Map<String, Any?>`` 또는
 * ``List<...>``를 Postgres jsonb에 직접 매핑. Jackson(Spring Boot 자동등록)이
 * Kotlin 데이터 클래스를 알아서 직렬화한다.
 *
 * P2.11 — retry-aware 칼럼:
 * - ``userPronunciation`` : 최신 시도의 발음 (mutable)
 * - ``feedbackJson``       : 최신 시도의 phoneme 결과 (mutable)
 * - ``previousUserPronunciation`` : 직전 시도 발음 백업 (비교 뷰용)
 * - ``attemptCount``       : 누적 시도 횟수 (신규 = 1)
 * - ``lastAttemptedAt``    : 최신 시도 시각 (신규 = null)
 */
@Entity
@Table(name = "user_practices")
class UserPractice(
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    val user: User,

    @Column(name = "original_text") val originalText: String? = null,
    @Column(name = "standard_pronunciation") val standardPronunciation: String? = null,

    /**
     * 최신 시도의 사용자 발음. PATCH /attempt 에서 업데이트된다.
     * var로 선언해야 retry 시 갱신 가능.
     */
    @Column(name = "user_pronunciation")
    var userPronunciation: String? = null,

    /**
     * phoneme-level diagnoses + notice + recognized_text 등 신규 필드 일체.
     * null = 레거시 페이로드 또는 phoneme 데이터 없음. 키 구조는 FE TypeScript의
     * ``PronunciationResultItem``과 동일(WS0 동결).
     * PATCH /attempt 에서 새 결과로 교체된다.
     */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "feedback_json", columnDefinition = "jsonb")
    var feedbackJson: Map<String, Any?>? = null,

    // ── P2.11 retry 칼럼 ──────────────────────────────────────────────────────
    /**
     * 직전 시도의 사용자 발음 백업. 최초 저장(attemptCount=1) 에서는 null.
     * PATCH /attempt 호출 시 현재 ``userPronunciation`` 값을 여기 복사 후
     * ``userPronunciation`` 을 갱신한다.
     */
    @Column(name = "previous_user_pronunciation")
    var previousUserPronunciation: String? = null,

    /** 누적 시도 횟수. POST /bookmarks 로 최초 저장 시 1. PATCH /attempt 마다 +1. */
    @Column(name = "attempt_count", nullable = false)
    var attemptCount: Int = 1,

    /**
     * 마지막으로 retry를 기록한 시각. 최초 저장 시 null.
     * PATCH /attempt 호출 시 현재 시각으로 갱신.
     */
    @Column(name = "last_attempted_at")
    var lastAttemptedAt: LocalDateTime? = null,
    // ─────────────────────────────────────────────────────────────────────────

    /**
     * Track 2 — surface_policy A/B split bucket the originating utterance was
     * assigned to. Values: `"A"` / `"B"` when SURFACE_POLICY_AB_ENABLED=true
     * on speech-worker, `"off"` when disabled. `null` for rows written before
     * V8 / by clients that don't echo the field. Used by
     * BE/speech-worker/scripts/ab_report.py to compute the bookmark/utterance
     * reward ratio per bucket.
     */
    @Column(name = "ab_bucket", length = 8)
    var abBucket: String? = null,

    @OneToMany(mappedBy = "practice", cascade = [CascadeType.ALL], orphanRemoval = true)
    val feedbacks: MutableList<UserPracticeFeedback> = mutableListOf(),
) : BaseEntity()

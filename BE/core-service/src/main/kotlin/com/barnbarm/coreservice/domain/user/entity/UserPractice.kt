package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*
import org.hibernate.annotations.JdbcTypeCode
import org.hibernate.type.SqlTypes

/**
 * WS4 — `feedbackJson` 컬럼에 ai-service가 보낸 phoneme-level 결과(WordPronunciationResult
 * 배열 또는 원본 응답 dict)를 jsonb로 통째 보관한다. WS7에서 통계용 자식 엔티티
 * ``user_practice_phonemes``로 정규화할 때까지는 이 단일 컬럼이 SoT.
 *
 * Hibernate 6의 ``@JdbcTypeCode(SqlTypes.JSON)``로 ``Map<String, Any?>`` 또는
 * ``List<...>``를 Postgres jsonb에 직접 매핑. Jackson(Spring Boot 자동등록)이
 * Kotlin 데이터 클래스를 알아서 직렬화한다.
 */
@Entity
@Table(name = "user_practices")
class UserPractice(
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    val user: User,

    @Column(name = "original_text") val originalText: String? = null,
    @Column(name = "standard_pronunciation") val standardPronunciation: String? = null,
    @Column(name = "user_pronunciation") val userPronunciation: String? = null,

    /**
     * phoneme-level diagnoses + notice + recognized_text 등 신규 필드 일체.
     * null = 레거시 페이로드 또는 phoneme 데이터 없음. 키 구조는 FE TypeScript의
     * ``PronunciationResultItem``과 동일(WS0 동결).
     */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "feedback_json", columnDefinition = "jsonb")
    val feedbackJson: Map<String, Any?>? = null,

    @OneToMany(mappedBy = "practice", cascade = [CascadeType.ALL], orphanRemoval = true)
    val feedbacks: MutableList<UserPracticeFeedback> = mutableListOf(),
) : BaseEntity()

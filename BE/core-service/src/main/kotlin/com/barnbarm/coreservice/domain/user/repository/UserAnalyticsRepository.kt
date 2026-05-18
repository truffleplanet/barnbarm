package com.barnbarm.coreservice.domain.user.repository

import com.barnbarm.coreservice.domain.user.entity.UserPractice
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param

/**
 * P2.9 — 학습 분석 마이페이지 집계 전용 read-only 리포지토리.
 *
 * 모든 쿼리는 ``user_id`` 로 필터링한다. JSONB 조회는 JPQL이 지원하지 않아
 * native query 로 작성. Projection 인터페이스는 Spring Data 가 동적 proxy 로
 * 매핑한다.
 */
interface UserAnalyticsRepository : JpaRepository<UserPractice, Long> {

    /** 총 발음 시도(user_practices row count). */
    @Query(value = "SELECT COUNT(*) FROM user_practices WHERE user_id = :userId", nativeQuery = true)
    fun countPracticesByUserId(@Param("userId") userId: Long): Long

    /**
     * 오답노트 저장 수 — feedbacks 가 1개 이상인 practice 수.
     * P2.9 컨텍스트(작업 문서)에서 "user_practice_feedbacks row count"라 했지만,
     * 한 practice 가 여러 feedback row 를 만들기 때문에 그대로 count 하면 시도수 ≠ 북마크 수가 안 맞는다.
     * "북마크 = practice" 단위로 노출하는 게 자연스러우므로 distinct practice 수를 집계한다.
     */
    @Query(
        value = """
            SELECT COUNT(DISTINCT p.id) FROM user_practices p
            JOIN user_practice_feedbacks f ON f.practice_id = p.id
            WHERE p.user_id = :userId
        """,
        nativeQuery = true,
    )
    fun countBookmarksByUserId(@Param("userId") userId: Long): Long

    /**
     * 약점 음운 변화 TOP N — feedback.type 별 등장 횟수 내림차순.
     * pronunciation_type 컬럼이 곧 ai-service 가 보낸 ``feedback[].type``(한국어 라벨).
     * NULL 은 제외 (분석 데이터 없는 레거시 row).
     */
    @Query(
        value = """
            SELECT f.pronunciation_type AS type, COUNT(*) AS cnt
            FROM user_practices p
            JOIN user_practice_feedbacks f ON f.practice_id = p.id
            WHERE p.user_id = :userId AND f.pronunciation_type IS NOT NULL
            GROUP BY f.pronunciation_type
            ORDER BY cnt DESC, f.pronunciation_type ASC
            LIMIT :limit
        """,
        nativeQuery = true,
    )
    fun findTopPhonologicalProcesses(
        @Param("userId") userId: Long,
        @Param("limit") limit: Int,
    ): List<WeakProcessProjection>

    /**
     * 약점 L1 시그니처 TOP N — feedback_json.phonemeResults[].l1Signature 별
     * 등장 횟수 내림차순. ``isCorrect = false`` 인 phoneme 만 카운트한다.
     *
     * 모든 phoneme 항목은 ai-service 가 항상 ``isCorrect`` 필드를 채우므로
     * null 인 케이스를 별도 처리하지 않는다. 알 수 없는 형태(JSON 손상)는
     * row 가 제외돼 통계에 잡히지 않는다.
     *
     * jsonb_array_elements 로 펼친 뒤 ``->>'l1Signature'`` 로 추출. NULL signature 는 제외.
     */
    @Query(
        value = """
            SELECT phoneme->>'l1Signature' AS signature, COUNT(*) AS cnt
            FROM user_practices p,
                 jsonb_array_elements(p.feedback_json -> 'phonemeResults') AS phoneme
            WHERE p.user_id = :userId
              AND p.feedback_json -> 'phonemeResults' IS NOT NULL
              AND jsonb_typeof(p.feedback_json -> 'phonemeResults') = 'array'
              AND phoneme->>'l1Signature' IS NOT NULL
              AND (phoneme->>'isCorrect')::boolean IS DISTINCT FROM TRUE
            GROUP BY phoneme->>'l1Signature'
            ORDER BY cnt DESC, signature ASC
            LIMIT :limit
        """,
        nativeQuery = true,
    )
    fun findTopL1Signatures(
        @Param("userId") userId: Long,
        @Param("limit") limit: Int,
    ): List<WeakSignatureProjection>

    /**
     * 최근 N일 일별 활동 — created_at::date 별 row count.
     * DB 기본 timezone 으로 날짜 grouping (현재 환경: UTC).
     * 데이터가 없는 날은 결과에 포함되지 않으므로 service layer 에서 fill-in 한다.
     */
    @Query(
        value = """
            SELECT DATE(created_at) AS day, COUNT(*) AS cnt
            FROM user_practices
            WHERE user_id = :userId
              AND created_at >= :sinceTs
            GROUP BY DATE(created_at)
            ORDER BY day ASC
        """,
        nativeQuery = true,
    )
    fun findDailyActivitySince(
        @Param("userId") userId: Long,
        @Param("sinceTs") sinceTs: java.time.LocalDateTime,
    ): List<DailyActivityProjection>

    /**
     * 최근 N일간의 phoneme-level 정확도 평균 (0.0 ~ 1.0).
     * isCorrect 분모/분자 비율 — phonemeResults 가 없는 row 는 분모에 포함되지 않는다.
     * 데이터가 없으면 null 을 반환 (COUNT = 0 일 때).
     */
    @Query(
        value = """
            SELECT
                CASE
                    WHEN COUNT(phoneme) = 0 THEN NULL
                    ELSE SUM(CASE WHEN COALESCE((phoneme->>'isCorrect')::boolean, false) THEN 1 ELSE 0 END)::float / COUNT(phoneme)
                END
            FROM user_practices p,
                 jsonb_array_elements(p.feedback_json -> 'phonemeResults') AS phoneme
            WHERE p.user_id = :userId
              AND p.created_at >= :sinceTs
              AND p.feedback_json -> 'phonemeResults' IS NOT NULL
              AND jsonb_typeof(p.feedback_json -> 'phonemeResults') = 'array'
        """,
        nativeQuery = true,
    )
    fun findAverageAccuracySince(
        @Param("userId") userId: Long,
        @Param("sinceTs") sinceTs: java.time.LocalDateTime,
    ): Double?
}

interface WeakProcessProjection {
    fun getType(): String
    fun getCnt(): Long
}

interface WeakSignatureProjection {
    fun getSignature(): String
    fun getCnt(): Long
}

interface DailyActivityProjection {
    fun getDay(): java.sql.Date
    fun getCnt(): Long
}

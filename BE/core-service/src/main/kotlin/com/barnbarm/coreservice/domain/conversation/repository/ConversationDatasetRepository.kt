package com.barnbarm.coreservice.domain.conversation.repository

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.conversation.entity.ConversationDataset
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query

interface ConversationDatasetRepository : JpaRepository<ConversationDataset, Long> {

    @Query(
        value = "SELECT * FROM conversation_datasets WHERE category = :#{#category.name()} ORDER BY RANDOM() LIMIT 1",
        nativeQuery = true,
    )
    fun findRandomByCategory(category: ConversationCategory): ConversationDataset?

    /**
     * L1/난이도 선호도를 반영한 가중 랜덤 픽.
     *
     * 가중치 규칙 (높을수록 먼저):
     *   - targetL1 + difficulty 모두 일치  : weight 4
     *   - targetL1만 일치 (difficulty null 또는 불일치) : weight 3
     *   - difficulty만 일치 (targetL1 null) : weight 2
     *   - 둘 다 null (일반 풀)            : weight 1
     *   - 그 외 (다른 L1 지정)            : weight 0 → 제외
     *
     * :preferredL1 / :preferredDifficulty 가 null 이면 해당 조건은 무시되어
     * 일반 풀 전체에서 균등 랜덤으로 폴백한다.
     */
    @Query(
        value = """
            SELECT *
            FROM conversation_datasets
            WHERE category = :#{#category.name()}
              AND (
                    target_l1 IS NULL
                    OR :preferredL1 IS NULL
                    OR target_l1 = :preferredL1
                  )
            ORDER BY
              (
                CASE
                  WHEN target_l1 = :preferredL1
                       AND difficulty = :preferredDifficulty
                       AND :preferredL1 IS NOT NULL
                       AND :preferredDifficulty IS NOT NULL
                  THEN 4
                  WHEN target_l1 = :preferredL1
                       AND :preferredL1 IS NOT NULL
                  THEN 3
                  WHEN target_l1 IS NULL
                       AND difficulty = :preferredDifficulty
                       AND :preferredDifficulty IS NOT NULL
                  THEN 2
                  ELSE 1
                END
              ) * RANDOM() DESC
            LIMIT 1
        """,
        nativeQuery = true,
    )
    fun findRandomByCategoryAndL1Preference(
        category: ConversationCategory,
        preferredL1: String?,
        preferredDifficulty: String?,
    ): ConversationDataset?
}

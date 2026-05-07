package com.barnbarm.coreservice.domain.conversation.repository

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.conversation.entity.ConversationDataset
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query

interface ConversationDatasetRepository : JpaRepository<ConversationDataset, Long> {

    @Query(
        value = "SELECT * FROM conversation_datasets WHERE category = :#{#category.name()} ORDER BY RANDOM() LIMIT 1",
        nativeQuery = true,
    )
    fun findRandomByCategory(category: ConversationCategory): ConversationDataset?
}

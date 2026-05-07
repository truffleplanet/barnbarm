package com.barnbarm.coreservice.domain.conversation.entity

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.Table

@Entity
@Table(name = "conversation_datasets")
class ConversationDataset(

    @Column(name = "category")
    @Enumerated(EnumType.STRING)
    var category: ConversationCategory? = null,

    @Column(name = "question")
    var question: String? = null,

) : BaseEntity()

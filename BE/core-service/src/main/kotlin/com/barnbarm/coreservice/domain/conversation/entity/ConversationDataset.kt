package com.barnbarm.coreservice.domain.conversation.entity

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.common.NationalCode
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

    /**
     * 이 시나리오가 특정 L1 학습자에게 특화된 경우 해당 국가코드. null = 모든 학습자 공통 풀.
     *
     * 예) 종성 ㄹ 탈락 패턴이 포함된 문장 → VIETNAM
     */
    @Column(name = "target_l1")
    @Enumerated(EnumType.STRING)
    var targetL1: NationalCode? = null,

    /**
     * 시나리오 난이도. null = 미지정(일반 풀). JPA ddl-auto / Flyway V4 마이그레이션으로 추가.
     */
    @Column(name = "difficulty")
    @Enumerated(EnumType.STRING)
    var difficulty: Difficulty? = null,

) : BaseEntity()

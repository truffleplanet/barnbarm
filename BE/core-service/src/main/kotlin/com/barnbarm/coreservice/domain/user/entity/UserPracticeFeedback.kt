package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*

@Entity
@Table(name = "user_practice_feedbacks")
class UserPracticeFeedback(
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "practice_id", nullable = false)
    val practice: UserPractice,

    @Column(name = "pronunciation_type") val pronunciationType: String? = null,
    @Column(name = "content", columnDefinition = "TEXT") val content: String? = null,
) : BaseEntity()

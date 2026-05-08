package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*

@Entity
@Table(name = "user_practices")
class UserPractice(
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    val user: User,

    @Column(name = "original_text") val originalText: String? = null,
    @Column(name = "standard_pronunciation") val standardPronunciation: String? = null,
    @Column(name = "user_pronunciation") val userPronunciation: String? = null,

    @OneToMany(mappedBy = "practice", cascade = [CascadeType.ALL], orphanRemoval = true)
    val feedbacks: MutableList<UserPracticeFeedback> = mutableListOf(),
) : BaseEntity()

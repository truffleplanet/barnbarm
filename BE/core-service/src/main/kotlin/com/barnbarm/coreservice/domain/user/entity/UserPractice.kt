package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*

@Entity
@Table(name = "user_practices")
class UserPractice(
        @ManyToOne(fetch = FetchType.LAZY)
        @JoinColumn(name = "user_id", nullable = false)
        val user: User,
        @Column(name = "user_pronunciation") val userPronunciation: String? = null,
        @Column(name = "standard_pronunciation") val standardPronunciation: String? = null,
        @Enumerated(EnumType.STRING)
        @Column(name = "pronunciation_type")
        val pronunciationType: PronunciationType? = null,
        @Column(name = "original_text") val originalText: String? = null,
        @Column(name = "content", columnDefinition = "TEXT") val content: String? = null,
) : BaseEntity()

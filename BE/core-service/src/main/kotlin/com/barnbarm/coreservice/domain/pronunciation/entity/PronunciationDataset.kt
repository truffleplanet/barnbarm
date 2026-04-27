package com.barnbarm.coreservice.domain.pronunciation.entity

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*

@Entity
@Table(name = "pronunciation_datasets")
class PronunciationDataset(

    @Column(name = "pronunciation_type")
    @Enumerated(EnumType.STRING)
    var pronunciationType: PronunciationType? = null,

    @Column(name = "original_text")
    var originalText: String? = null,

    @Column(name = "standard_pronunciation")
    var standardPronunciation: String? = null,

    @Column(name = "description")
    var description: String? = null,

) : BaseEntity()
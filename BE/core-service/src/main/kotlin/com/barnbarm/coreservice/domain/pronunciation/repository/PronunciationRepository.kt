package com.barnbarm.coreservice.domain.pronunciation.repository

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.domain.pronunciation.entity.PronunciationDataset
import org.springframework.data.jpa.repository.JpaRepository

interface PronunciationRepository : JpaRepository<PronunciationDataset, Long> {
    fun findAllByPronunciationType(pronunciationType: PronunciationType): List<PronunciationDataset>
}
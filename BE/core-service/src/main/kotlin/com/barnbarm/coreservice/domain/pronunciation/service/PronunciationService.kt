package com.barnbarm.coreservice.domain.pronunciation.service

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.domain.pronunciation.dto.response.PronunciationResponse
import com.barnbarm.coreservice.domain.pronunciation.repository.PronunciationRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class PronunciationService(
    private val pronunciationRepository: PronunciationRepository
) {

    @Transactional(readOnly = true)
    fun getByCategory(pronunciationType: PronunciationType): List<PronunciationResponse> =
        pronunciationRepository.findAllByPronunciationType(pronunciationType)
            .map { dataset ->
                PronunciationResponse(
                    datasetId = dataset.id,
                    originalText = dataset.originalText!!,
                    pronunciation = dataset.standardPronunciation!!,
                )
            }
}
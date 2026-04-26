package com.barnbarm.coreservice.domain.pronunciation.service

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.domain.pronunciation.entity.PronunciationDataset
import com.barnbarm.coreservice.domain.pronunciation.repository.PronunciationRepository
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.InjectMocks
import org.mockito.Mock
import org.mockito.junit.jupiter.MockitoExtension
import org.mockito.kotlin.given

@ExtendWith(MockitoExtension::class)
class PronunciationServiceTest {

    @Mock private lateinit var pronunciationRepository: PronunciationRepository
    @InjectMocks private lateinit var service: PronunciationService

    @Test
    fun `유형에 해당하는 데이터셋을 CategoryResult 리스트로 반환한다`() {
        val type = PronunciationType.NASALIZATION
        val datasets = listOf(
            PronunciationDataset(pronunciationType = type, originalText = "국물", standardPronunciation = "궁물", description = "받침 ㄱ이 비음 ㅁ 앞에서 ㅇ으로 교체"),
            PronunciationDataset(pronunciationType = type, originalText = "입문", standardPronunciation = "임문", description = "받침 ㅂ이 비음 ㅁ 앞에서 ㅁ으로 교체"),
        )
        given(pronunciationRepository.findAllByPronunciationType(type)).willReturn(datasets)

        val result = service.getByCategory(type)

        assertEquals(2, result.size)
        assertEquals("국물", result[0].originalText)
        assertEquals("궁물", result[0].pronunciation)
        assertEquals("입문", result[1].originalText)
        assertEquals("임문", result[1].pronunciation)
    }

    @Test
    fun `해당 유형의 데이터셋이 없으면 빈 리스트를 반환한다`() {
        val type = PronunciationType.GLIDE_INSERTION
        given(pronunciationRepository.findAllByPronunciationType(type)).willReturn(emptyList())

        val result = service.getByCategory(type)

        assertTrue(result.isEmpty())
    }
}
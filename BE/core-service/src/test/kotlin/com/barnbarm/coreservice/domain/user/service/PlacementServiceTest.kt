package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.user.dto.request.PlacementAttempt
import com.barnbarm.coreservice.domain.user.dto.request.PlacementPhonemeResult
import com.barnbarm.coreservice.domain.user.dto.request.PlacementSubmitRequest
import com.barnbarm.coreservice.domain.user.dto.request.PlacementWordResult
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.Mock
import org.mockito.Mockito.`when`
import org.mockito.junit.jupiter.MockitoExtension
import java.util.Optional

@ExtendWith(MockitoExtension::class)
@DisplayName("PlacementService 테스트")
class PlacementServiceTest {

    @Mock private lateinit var userRepository: UserRepository

    private lateinit var service: PlacementService

    @BeforeEach
    fun setUp() {
        service = PlacementService(userRepository)
    }

    private fun createUser() = User(
        email = "test@test.com",
        password = "pw",
        nickname = "tester",
        imageUrl = "img.png",
    )

    private fun word(correct: Boolean, l1Signature: String? = null) = PlacementWordResult(
        isCorrect = correct,
        phonemeResults = if (l1Signature != null) {
            listOf(PlacementPhonemeResult(isCorrect = false, l1Signature = l1Signature))
        } else {
            null
        },
    )

    private fun wordWithPhonemes(correct: Boolean, vararg signatures: String) = PlacementWordResult(
        isCorrect = correct,
        phonemeResults = signatures.map {
            PlacementPhonemeResult(isCorrect = false, l1Signature = it)
        },
    )

    private fun attempt(
        sentenceId: String = "p-beg-01",
        text: String = "안녕하세요.",
        words: List<PlacementWordResult> = listOf(word(true)),
    ) = PlacementAttempt(sentenceId = sentenceId, sentenceText = text, wordResults = words)

    @Nested
    @DisplayName("computeLevel")
    inner class ComputeLevelTest {

        @Test
        fun `정답률 85퍼센트 이상이면 ADVANCED`() {
            val words = (1..17).map { word(true) } + (1..3).map { word(false) } // 17/20 = 0.85
            assertEquals(Difficulty.ADVANCED, service.computeLevel(words))
        }

        @Test
        fun `정답률 60퍼센트 이상 85퍼센트 미만이면 INTERMEDIATE`() {
            val words = (1..15).map { word(true) } + (1..5).map { word(false) } // 15/20 = 0.75
            assertEquals(Difficulty.INTERMEDIATE, service.computeLevel(words))
        }

        @Test
        fun `정답률 60퍼센트 미만이면 BEGINNER`() {
            val words = (1..5).map { word(true) } + (1..15).map { word(false) } // 5/20 = 0.25
            assertEquals(Difficulty.BEGINNER, service.computeLevel(words))
        }

        @Test
        fun `정확히 60퍼센트는 INTERMEDIATE`() {
            val words = (1..3).map { word(true) } + (1..2).map { word(false) } // 3/5 = 0.6
            assertEquals(Difficulty.INTERMEDIATE, service.computeLevel(words))
        }

        @Test
        fun `정확히 85퍼센트는 ADVANCED`() {
            val words = (1..17).map { word(true) } + (1..3).map { word(false) } // 17/20 = 0.85
            assertEquals(Difficulty.ADVANCED, service.computeLevel(words))
        }
    }

    @Nested
    @DisplayName("computeWeakSignatures")
    inner class ComputeWeakSignaturesTest {

        @Test
        fun `시그니처 빈도 내림차순 TOP 3을 반환한다`() {
            val words = listOf(
                wordWithPhonemes(false, "VI_CODA_LIQUID_LOSS", "VI_CODA_LIQUID_LOSS", "VI_TENSE_CONSONANT_FAILURE"),
                wordWithPhonemes(false, "VI_CODA_LIQUID_LOSS", "ZH_ASPIRATION_DEFICIT"),
                wordWithPhonemes(false, "ZH_ASPIRATION_DEFICIT", "JA_GLIDE_DROP"),
            )

            val result = service.computeWeakSignatures(words)

            assertEquals(3, result.size)
            assertEquals("VI_CODA_LIQUID_LOSS", result[0].l1Signature)
            assertEquals(3L, result[0].count)
            assertEquals("ZH_ASPIRATION_DEFICIT", result[1].l1Signature)
            assertEquals(2L, result[1].count)
            // 나머지 2개는 1회씩 — 알파벳 순으로 JA_GLIDE_DROP 가 VI_TENSE_CONSONANT_FAILURE 보다 우선
            assertEquals("JA_GLIDE_DROP", result[2].l1Signature)
            assertEquals(1L, result[2].count)
        }

        @Test
        fun `라벨이 lookup 에 없으면 키를 그대로 라벨로 사용`() {
            val words = listOf(
                wordWithPhonemes(false, "UNKNOWN_SIG"),
            )

            val result = service.computeWeakSignatures(words)

            assertEquals(1, result.size)
            assertEquals("UNKNOWN_SIG", result[0].l1Signature)
            assertEquals("UNKNOWN_SIG", result[0].label)
        }

        @Test
        fun `phoneme isCorrect=true 인 항목은 무시한다`() {
            val words = listOf(
                PlacementWordResult(
                    isCorrect = false,
                    phonemeResults = listOf(
                        PlacementPhonemeResult(isCorrect = true, l1Signature = "VI_CODA_LIQUID_LOSS"),
                        PlacementPhonemeResult(isCorrect = false, l1Signature = "ZH_ASPIRATION_DEFICIT"),
                    ),
                ),
            )

            val result = service.computeWeakSignatures(words)

            assertEquals(1, result.size)
            assertEquals("ZH_ASPIRATION_DEFICIT", result[0].l1Signature)
        }

        @Test
        fun `l1Signature 가 null 인 항목은 무시한다`() {
            val words = listOf(
                PlacementWordResult(
                    isCorrect = false,
                    phonemeResults = listOf(
                        PlacementPhonemeResult(isCorrect = false, l1Signature = null),
                        PlacementPhonemeResult(isCorrect = false, l1Signature = "VI_TENSE_CONSONANT_FAILURE"),
                    ),
                ),
            )

            val result = service.computeWeakSignatures(words)

            assertEquals(1, result.size)
            assertEquals("VI_TENSE_CONSONANT_FAILURE", result[0].l1Signature)
        }

        @Test
        fun `phonemeResults 가 전부 비어 있으면 빈 리스트`() {
            val words = listOf(word(true), word(true), word(true))
            assertTrue(service.computeWeakSignatures(words).isEmpty())
        }
    }

    @Nested
    @DisplayName("recommendCategory")
    inner class RecommendCategoryTest {

        @Test
        fun `BEGINNER → 소비`() {
            assertEquals(ConversationCategory.SHOPPING, service.recommendCategory(Difficulty.BEGINNER))
        }

        @Test
        fun `INTERMEDIATE → 교통`() {
            assertEquals(ConversationCategory.TRANSPORTATION, service.recommendCategory(Difficulty.INTERMEDIATE))
        }

        @Test
        fun `ADVANCED → 직장 학교`() {
            assertEquals(ConversationCategory.WORK_AND_SCHOOL, service.recommendCategory(Difficulty.ADVANCED))
        }
    }

    @Nested
    @DisplayName("submit — 정상/이상 케이스")
    inner class SubmitTest {

        @Test
        fun `정상 5문장 — INTERMEDIATE 레벨 + 약점 TOP3 + 추천 카테고리`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            // 단어 10개 중 7개 정답 (0.7) → INTERMEDIATE
            val words = (1..7).map { word(true) } + listOf(
                wordWithPhonemes(false, "VI_CODA_LIQUID_LOSS", "VI_CODA_LIQUID_LOSS"),
                wordWithPhonemes(false, "VI_TENSE_CONSONANT_FAILURE"),
                wordWithPhonemes(false, "ZH_ASPIRATION_DEFICIT"),
            )
            val request = PlacementSubmitRequest(
                attempts = listOf(
                    attempt("p-1", "안녕하세요.", words.subList(0, 2)),
                    attempt("p-2", "물 주세요.", words.subList(2, 4)),
                    attempt("p-3", "오늘 날씨가 좋네요.", words.subList(4, 6)),
                    attempt("p-4", "여기서 가까운 카페가 어디예요?", words.subList(6, 8)),
                    attempt("p-5", "환불 절차에 대해 안내드리겠습니다.", words.subList(8, 10)),
                ),
            )

            val result = service.submit(1L, request)

            assertEquals(Difficulty.INTERMEDIATE, result.level)
            assertEquals("교통", result.recommendedStartCategory)
            assertEquals(3, result.weakSignatures.size)
            assertEquals("VI_CODA_LIQUID_LOSS", result.weakSignatures[0].l1Signature)
            assertEquals(2L, result.weakSignatures[0].count)

            // User 엔티티가 업데이트 됐는지 검증 — applyPlacement 호출 효과
            assertTrue(user.placementCompleted)
            assertEquals(Difficulty.INTERMEDIATE, user.placementLevel)
            assertNotNull(user.placementCompletedAt)
            assertEquals(
                listOf("VI_CODA_LIQUID_LOSS", "VI_TENSE_CONSONANT_FAILURE", "ZH_ASPIRATION_DEFICIT"),
                user.placementWeakSignatures,
            )
        }

        @Test
        fun `약점이 전혀 없으면 weakSignatures는 빈 리스트이고 User는 null로 저장된다`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            // 모든 단어 정답 (5/5 = 1.0) → ADVANCED + 약점 없음
            val attempts = (1..5).map { i ->
                attempt("p-$i", "문장 $i", listOf(word(true), word(true)))
            }
            val request = PlacementSubmitRequest(attempts = attempts)

            val result = service.submit(1L, request)

            assertEquals(Difficulty.ADVANCED, result.level)
            assertTrue(result.weakSignatures.isEmpty())
            assertEquals("직장/학교", result.recommendedStartCategory)

            assertTrue(user.placementCompleted)
            // ifEmpty { null } — jsonb 컬럼에 빈 리스트 대신 null 저장
            assertNull(user.placementWeakSignatures)
        }

        @Test
        fun `attempts 수가 MIN_ATTEMPTS 미만이면 INVALID_INPUT`() {
            val request = PlacementSubmitRequest(
                attempts = listOf(
                    attempt("p-1", "문장 1"),
                    attempt("p-2", "문장 2"),
                ),
            )

            val exception = assertThrows<BusinessException> {
                service.submit(1L, request)
            }
            assertEquals(ErrorCode.INVALID_INPUT, exception.baseCode)
        }

        @Test
        fun `attempts 수가 MAX_ATTEMPTS 초과면 INVALID_INPUT`() {
            val attempts = (1..11).map {
                attempt("p-$it", "문장 $it")
            }
            val request = PlacementSubmitRequest(attempts = attempts)

            val exception = assertThrows<BusinessException> {
                service.submit(1L, request)
            }
            assertEquals(ErrorCode.INVALID_INPUT, exception.baseCode)
        }

        @Test
        fun `중복 sentenceId 가 있으면 INVALID_INPUT`() {
            val request = PlacementSubmitRequest(
                attempts = listOf(
                    attempt("p-1", "문장 1"),
                    attempt("p-2", "문장 2"),
                    attempt("p-1", "문장 1 dup"),
                ),
            )

            val exception = assertThrows<BusinessException> {
                service.submit(1L, request)
            }
            assertEquals(ErrorCode.INVALID_INPUT, exception.baseCode)
        }

        @Test
        fun `wordResults 가 전부 비어 있으면 INVALID_INPUT`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val request = PlacementSubmitRequest(
                attempts = listOf(
                    attempt("p-1", "문장 1", words = emptyList()),
                    attempt("p-2", "문장 2", words = emptyList()),
                    attempt("p-3", "문장 3", words = emptyList()),
                ),
            )

            val exception = assertThrows<BusinessException> {
                service.submit(1L, request)
            }
            assertEquals(ErrorCode.INVALID_INPUT, exception.baseCode)
        }

        @Test
        fun `존재하지 않는 유저면 USER_NOT_FOUND`() {
            `when`(userRepository.findById(99L)).thenReturn(Optional.empty())

            val attempts = (1..3).map { attempt("p-$it", "문장 $it") }
            val request = PlacementSubmitRequest(attempts = attempts)

            val exception = assertThrows<BusinessException> {
                service.submit(99L, request)
            }
            assertEquals(ErrorCode.USER_NOT_FOUND, exception.baseCode)
        }
    }

    @Nested
    @DisplayName("getStatus")
    inner class GetStatusTest {

        @Test
        fun `미완료 사용자는 placementCompleted=false 만 응답`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val result = service.getStatus(1L)

            assertFalse(result.placementCompleted)
            assertNull(result.level)
            assertNull(result.weakSignatures)
            assertNull(result.recommendedStartCategory)
        }

        @Test
        fun `완료 사용자는 저장된 결과를 그대로 응답`() {
            val user = createUser().apply {
                applyPlacement(
                    level = Difficulty.BEGINNER,
                    weakSignatures = listOf("VI_CODA_LIQUID_LOSS", "VI_TENSE_CONSONANT_FAILURE"),
                )
            }
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val result = service.getStatus(1L)

            assertTrue(result.placementCompleted)
            assertEquals(Difficulty.BEGINNER, result.level)
            assertEquals("소비", result.recommendedStartCategory)
            assertEquals(2, result.weakSignatures?.size)
            assertEquals("VI_CODA_LIQUID_LOSS", result.weakSignatures?.get(0)?.l1Signature)
            // 라벨은 L1SignatureLabels 에서 매핑된 값
            assertEquals("종성 ㄹ", result.weakSignatures?.get(0)?.label)
        }

        @Test
        fun `존재하지 않는 유저면 USER_NOT_FOUND`() {
            `when`(userRepository.findById(99L)).thenReturn(Optional.empty())

            val exception = assertThrows<BusinessException> {
                service.getStatus(99L)
            }
            assertEquals(ErrorCode.USER_NOT_FOUND, exception.baseCode)
        }
    }
}

package com.barnbarm.coreservice.domain.conversation.service

import com.barnbarm.coreservice.domain.common.ConversationCategory
import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.conversation.entity.ConversationDataset
import com.barnbarm.coreservice.domain.conversation.repository.ConversationDatasetRepository
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.ResourceNotFoundException
import com.fasterxml.jackson.databind.ObjectMapper
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.Mock
import org.mockito.Mockito.verify
import org.mockito.Mockito.`when`
import org.mockito.junit.jupiter.MockitoExtension
import org.mockito.junit.jupiter.MockitoSettings
import org.mockito.kotlin.any
import org.mockito.kotlin.eq
import org.mockito.kotlin.isNull
import org.mockito.kotlin.never
import org.mockito.quality.Strictness
import org.springframework.data.redis.core.StringRedisTemplate
import org.springframework.data.redis.core.ValueOperations
import java.util.Optional

@ExtendWith(MockitoExtension::class)
@MockitoSettings(strictness = Strictness.LENIENT)
@DisplayName("ConversationService 테스트")
class ConversationServiceTest {

    @Mock private lateinit var conversationDatasetRepository: ConversationDatasetRepository
    @Mock private lateinit var userRepository: UserRepository
    @Mock private lateinit var redisTemplate: StringRedisTemplate
    @Mock private lateinit var valueOps: ValueOperations<String, String>

    private lateinit var service: ConversationService
    private val objectMapper = ObjectMapper()

    @BeforeEach
    fun setUp() {
        `when`(redisTemplate.opsForValue()).thenReturn(valueOps)
        `when`(valueOps.increment(any<String>())).thenReturn(1L)
        service = ConversationService(
            conversationDatasetRepository = conversationDatasetRepository,
            userRepository = userRepository,
            redisTemplate = redisTemplate,
            objectMapper = objectMapper,
        )
    }

    private fun dataset(
        question: String = "테스트 질문입니다.",
        targetL1: NationalCode? = null,
        difficulty: Difficulty? = null,
    ) = ConversationDataset(
        category = ConversationCategory.SHOPPING,
        question = question,
        targetL1 = targetL1,
        difficulty = difficulty,
    )

    private fun userWithL1(nationalCode: NationalCode?) = User(
        email = "test@test.com",
        password = "pw",
        nickname = "tester",
        imageUrl = "img.png",
        nationalCode = nationalCode,
    )

    private fun userWithL1AndLevel(nationalCode: NationalCode?, level: Difficulty?) = User(
        email = "test@test.com",
        password = "pw",
        nickname = "tester",
        imageUrl = "img.png",
        nationalCode = nationalCode,
        placementLevel = level,
    )

    @Nested
    @DisplayName("userId null — 비로그인 폴백")
    inner class AnonymousFallbackTest {

        @Test
        fun `userId가 null이면 userRepository를 조회하지 않고 일반 풀 random을 호출한다`() {
            val ds = dataset()
            `when`(
                conversationDatasetRepository.findRandomByCategory(ConversationCategory.SHOPPING)
            ).thenReturn(ds)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = null)

            assertEquals("테스트 질문입니다.", result.question)
            verify(userRepository, never()).findById(any())
            verify(conversationDatasetRepository).findRandomByCategory(ConversationCategory.SHOPPING)
            verify(conversationDatasetRepository, never()).findRandomByCategoryAndL1Preference(
                any(), any(), any()
            )
        }

        @Test
        fun `일반 풀에 시나리오가 없으면 ResourceNotFoundException이 발생한다`() {
            `when`(
                conversationDatasetRepository.findRandomByCategory(ConversationCategory.SHOPPING)
            ).thenReturn(null)

            assertThrows<ResourceNotFoundException> {
                service.createSession(ConversationCategory.SHOPPING, userId = null)
            }
        }
    }

    @Nested
    @DisplayName("userId 있음 — L1 조회")
    inner class AuthenticatedPickTest {

        @Test
        fun `nationalCode=VIETNAM이면 L1-aware 쿼리에 VIETNAM을 넘긴다`() {
            val viUser = userWithL1(NationalCode.VIETNAM)
            `when`(userRepository.findById(42L)).thenReturn(Optional.of(viUser))

            val viDataset = dataset(
                question = "베트남 특화 질문",
                targetL1 = NationalCode.VIETNAM,
            )
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("VIETNAM"),
                    isNull(),
                )
            ).thenReturn(viDataset)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 42L)

            assertEquals("베트남 특화 질문", result.question)
            verify(conversationDatasetRepository).findRandomByCategoryAndL1Preference(
                eq(ConversationCategory.SHOPPING),
                eq("VIETNAM"),
                isNull(),
            )
            verify(conversationDatasetRepository, never()).findRandomByCategory(any())
        }

        @Test
        fun `nationalCode=JAPAN이면 L1-aware 쿼리에 JAPAN을 넘긴다`() {
            val jaUser = userWithL1(NationalCode.JAPAN)
            `when`(userRepository.findById(10L)).thenReturn(Optional.of(jaUser))

            val jaDataset = dataset(
                question = "일본 특화 질문",
                targetL1 = NationalCode.JAPAN,
            )
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("JAPAN"),
                    isNull(),
                )
            ).thenReturn(jaDataset)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 10L)

            assertEquals("일본 특화 질문", result.question)
        }

        @Test
        fun `nationalCode=CHINA이면 L1-aware 쿼리에 CHINA을 넘긴다`() {
            val zhUser = userWithL1(NationalCode.CHINA)
            `when`(userRepository.findById(7L)).thenReturn(Optional.of(zhUser))

            val zhDataset = dataset(
                question = "중국 특화 질문",
                targetL1 = NationalCode.CHINA,
            )
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("CHINA"),
                    isNull(),
                )
            ).thenReturn(zhDataset)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 7L)

            assertEquals("중국 특화 질문", result.question)
        }

        @Test
        fun `nationalCode가 null이면 일반 풀 쿼리로 폴백한다`() {
            val noL1User = userWithL1(null)
            `when`(userRepository.findById(5L)).thenReturn(Optional.of(noL1User))

            val genericDataset = dataset(question = "일반 질문")
            `when`(
                conversationDatasetRepository.findRandomByCategory(ConversationCategory.SHOPPING)
            ).thenReturn(genericDataset)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 5L)

            assertEquals("일반 질문", result.question)
            verify(conversationDatasetRepository).findRandomByCategory(ConversationCategory.SHOPPING)
            verify(conversationDatasetRepository, never()).findRandomByCategoryAndL1Preference(
                any(), any(), any()
            )
        }

        @Test
        fun `userId 있지만 User 조회 실패 시 일반 풀 폴백한다`() {
            `when`(userRepository.findById(99L)).thenReturn(Optional.empty())

            val genericDataset = dataset(question = "일반 질문 폴백")
            `when`(
                conversationDatasetRepository.findRandomByCategory(ConversationCategory.SHOPPING)
            ).thenReturn(genericDataset)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 99L)

            assertEquals("일반 질문 폴백", result.question)
            verify(conversationDatasetRepository).findRandomByCategory(ConversationCategory.SHOPPING)
        }

        @Test
        fun `L1-aware 쿼리 결과가 null이면 ResourceNotFoundException이 발생한다`() {
            val viUser = userWithL1(NationalCode.VIETNAM)
            `when`(userRepository.findById(42L)).thenReturn(Optional.of(viUser))
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("VIETNAM"),
                    isNull(),
                )
            ).thenReturn(null)

            assertThrows<ResourceNotFoundException> {
                service.createSession(ConversationCategory.SHOPPING, userId = 42L)
            }
        }
    }

    @Nested
    @DisplayName("P3.15 — placement 레벨 difficulty 연결")
    inner class PlacementDifficultyTest {

        @Test
        fun `placement 완료 사용자는 L1-aware 쿼리에 placementLevel을 difficulty로 넘긴다`() {
            val user = userWithL1AndLevel(NationalCode.VIETNAM, Difficulty.INTERMEDIATE)
            `when`(userRepository.findById(20L)).thenReturn(Optional.of(user))

            val ds = dataset(question = "중급 베트남 특화 질문", difficulty = Difficulty.INTERMEDIATE, targetL1 = NationalCode.VIETNAM)
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("VIETNAM"),
                    eq("INTERMEDIATE"),
                )
            ).thenReturn(ds)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 20L)

            assertEquals("중급 베트남 특화 질문", result.question)
            verify(conversationDatasetRepository).findRandomByCategoryAndL1Preference(
                eq(ConversationCategory.SHOPPING),
                eq("VIETNAM"),
                eq("INTERMEDIATE"),
            )
        }

        @Test
        fun `nationalCode 없고 placement 완료 사용자는 L1=null + difficulty로 L1-aware 쿼리를 호출한다`() {
            val user = userWithL1AndLevel(null, Difficulty.BEGINNER)
            `when`(userRepository.findById(30L)).thenReturn(Optional.of(user))

            val ds = dataset(question = "초급 일반 질문", difficulty = Difficulty.BEGINNER)
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    isNull(),
                    eq("BEGINNER"),
                )
            ).thenReturn(ds)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 30L)

            assertEquals("초급 일반 질문", result.question)
            verify(conversationDatasetRepository, never()).findRandomByCategory(any())
            verify(conversationDatasetRepository).findRandomByCategoryAndL1Preference(
                eq(ConversationCategory.SHOPPING),
                isNull(),
                eq("BEGINNER"),
            )
        }

        @Test
        fun `placement 미완료 사용자(placementLevel=null)는 기존 동작 — isNull difficulty로 L1-aware 쿼리`() {
            val user = userWithL1AndLevel(NationalCode.JAPAN, null)
            `when`(userRepository.findById(40L)).thenReturn(Optional.of(user))

            val ds = dataset(question = "일본 일반 질문", targetL1 = NationalCode.JAPAN)
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.SHOPPING),
                    eq("JAPAN"),
                    isNull(),
                )
            ).thenReturn(ds)

            val result = service.createSession(ConversationCategory.SHOPPING, userId = 40L)

            assertEquals("일본 일반 질문", result.question)
            verify(conversationDatasetRepository).findRandomByCategoryAndL1Preference(
                eq(ConversationCategory.SHOPPING),
                eq("JAPAN"),
                isNull(),
            )
        }
    }

    @Nested
    @DisplayName("cold start — 모든 target_l1=null인 경우 회귀 없음")
    inner class ColdStartRegressionTest {

        @Test
        fun `cold start — L1 사용자에게 일반 풀 시나리오가 정상 반환된다`() {
            val viUser = userWithL1(NationalCode.VIETNAM)
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(viUser))

            // target_l1=null 시나리오 반환 (cold start 상태 모사)
            val genericDataset = dataset(question = "일반 질문 (target_l1=null)", targetL1 = null)
            `when`(
                conversationDatasetRepository.findRandomByCategoryAndL1Preference(
                    eq(ConversationCategory.EMERGENCY),
                    eq("VIETNAM"),
                    isNull(),
                )
            ).thenReturn(genericDataset)

            val result = service.createSession(ConversationCategory.EMERGENCY, userId = 1L)

            assertEquals("일반 질문 (target_l1=null)", result.question)
            assertEquals(1L, result.sessionId)
        }

        @Test
        fun `세션 응답 구조가 변경되지 않는다 — sessionId와 question만 포함`() {
            `when`(
                conversationDatasetRepository.findRandomByCategory(ConversationCategory.DIRECTIONS)
            ).thenReturn(dataset(question = "길 찾기 질문"))

            val result = service.createSession(ConversationCategory.DIRECTIONS, userId = null)

            assertEquals(1L, result.sessionId)
            assertEquals("길 찾기 질문", result.question)
        }
    }
}

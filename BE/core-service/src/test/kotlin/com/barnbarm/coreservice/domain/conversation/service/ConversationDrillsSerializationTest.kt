package com.barnbarm.coreservice.domain.conversation.service

import com.barnbarm.coreservice.domain.conversation.dto.response.ConversationAnalyzeResultResponse
import com.barnbarm.coreservice.domain.conversation.dto.response.ConversationDrillItem
import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import com.fasterxml.jackson.module.kotlin.readValue
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test

/**
 * ConversationAnalyzeResultResponse 직렬화 / 역직렬화 테스트.
 *
 * ai-service의 ``GET /conversations/analyze/{jobId}`` 응답이 이 DTO로 역직렬화될 때
 * ``drills`` 필드가 올바르게 처리되는지 검증한다.
 *
 * 세 가지 케이스:
 *  1. drills 필드가 명시적으로 채워진 정상 DONE 응답
 *  2. drills 필드가 빈 리스트인 응답 (conversation-worker 기본값)
 *  3. drills 필드가 absent인 legacy 응답 (빈 리스트로 폴백)
 */
@DisplayName("ConversationAnalyzeResultResponse drills 직렬화 테스트")
class ConversationDrillsSerializationTest {

    private val mapper = jacksonObjectMapper()

    @Nested
    @DisplayName("drills 필드 있음 — 정상 DONE 응답")
    inner class WithDrillsTest {

        @Test
        fun `drills 포함 JSON을 DTO로 역직렬화할 수 있다`() {
            val json = """
                {
                  "status": "DONE",
                  "userAnswer": "달빛이 예뻐요.",
                  "contextEvaluation": { "score": 82, "grade": "좋음", "feedback": "자연스러워요!" },
                  "pronunciationEvaluation": { "wordResults": [] },
                  "nextQuestion": "별 보러 나가실 건가요?",
                  "drills": [
                    { "canonical": "ㄹ", "realized": "", "exampleWords": ["달", "물", "겨울"] },
                    { "canonical": "ㄱ", "realized": "ㄲ", "exampleWords": ["가", "까"] }
                  ]
                }
            """.trimIndent()

            val result: ConversationAnalyzeResultResponse = mapper.readValue(json)

            assertEquals("DONE", result.status)
            assertEquals("달빛이 예뻐요.", result.userAnswer)
            assertEquals(82, result.contextEvaluation?.score)
            assertEquals("좋음", result.contextEvaluation?.grade)
            assertEquals("별 보러 나가실 건가요?", result.nextQuestion)
            assertEquals(2, result.drills.size)

            val firstDrill = result.drills[0]
            assertEquals("ㄹ", firstDrill.canonical)
            assertEquals("", firstDrill.realized)
            assertEquals(listOf("달", "물", "겨울"), firstDrill.exampleWords)

            val secondDrill = result.drills[1]
            assertEquals("ㄱ", secondDrill.canonical)
            assertEquals("ㄲ", secondDrill.realized)
        }

        @Test
        fun `drills DTO를 JSON으로 직렬화하면 camelCase 필드명을 사용한다`() {
            val dto = ConversationDrillItem(
                canonical = "ㄹ",
                realized = "",
                exampleWords = listOf("달", "물"),
            )
            val json = mapper.writeValueAsString(dto)
            val tree = mapper.readTree(json)

            assertTrue(tree.has("canonical"), "canonical 필드가 있어야 한다")
            assertTrue(tree.has("realized"), "realized 필드가 있어야 한다")
            assertTrue(tree.has("exampleWords"), "exampleWords(camelCase) 필드가 있어야 한다")
            assertEquals("ㄹ", tree.get("canonical").asText())
        }
    }

    @Nested
    @DisplayName("drills 빈 리스트 — conversation-worker 기본값")
    inner class EmptyDrillsTest {

        @Test
        fun `drills가 빈 리스트인 JSON을 역직렬화하면 빈 리스트를 반환한다`() {
            val json = """
                {
                  "status": "DONE",
                  "userAnswer": "안녕하세요.",
                  "contextEvaluation": { "score": 70, "grade": "좋음", "feedback": "좋아요" },
                  "pronunciationEvaluation": { "wordResults": [] },
                  "nextQuestion": "어디 가세요?",
                  "drills": []
                }
            """.trimIndent()

            val result: ConversationAnalyzeResultResponse = mapper.readValue(json)

            assertEquals("DONE", result.status)
            assertTrue(result.drills.isEmpty(), "빈 drills 리스트를 그대로 반환해야 한다")
        }
    }

    @Nested
    @DisplayName("drills 필드 absent — legacy 응답 호환")
    inner class LegacyAbsentDrillsTest {

        @Test
        fun `drills 필드가 없는 legacy JSON을 역직렬화하면 빈 리스트로 폴백한다`() {
            val json = """
                {
                  "status": "DONE",
                  "userAnswer": "감사합니다.",
                  "contextEvaluation": { "score": 90, "grade": "우수", "feedback": "훌륭해요!" },
                  "pronunciationEvaluation": { "wordResults": [] },
                  "nextQuestion": "또 오세요."
                }
            """.trimIndent()

            val result: ConversationAnalyzeResultResponse = mapper.readValue(json)

            assertEquals("DONE", result.status)
            // drills 필드 absent → default 빈 리스트
            assertTrue(result.drills.isEmpty(), "drills absent 시 빈 리스트가 기본값이어야 한다")
        }

        @Test
        fun `PENDING 상태 status 문자열만 있는 응답을 역직렬화할 수 있다`() {
            // PENDING 응답 시 ai-service는 status 외 다른 필드를 내보내지 않는다.
            // ConversationAnalyzeResultResponse 는 DONE 응답 컨트랙트 문서 역할이므로
            // 모든 nullable 필드가 absent여도 역직렬화 가능해야 한다.
            val json = """
                {
                  "status": "PENDING"
                }
            """.trimIndent()

            val result: ConversationAnalyzeResultResponse = mapper.readValue(json)
            assertEquals("PENDING", result.status)
            assertTrue(result.drills.isEmpty())
            assertTrue(result.contextEvaluation == null)
            assertTrue(result.nextQuestion == null)
        }
    }
}

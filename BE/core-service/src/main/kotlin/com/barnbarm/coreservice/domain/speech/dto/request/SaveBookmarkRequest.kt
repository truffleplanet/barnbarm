package com.barnbarm.coreservice.domain.speech.dto.request

/**
 * WS4 — phoneme-level 결과(`phonemeResults`), 인식 한글(`recognizedText`),
 * 발음 진단 안내(`notice`)를 FE → BE로 전달하는 신규 필드.
 *
 * 모두 nullable: 구버전 FE/legacy 페이로드는 새 필드 없이 그대로 동작.
 * 키 이름은 FE TypeScript의 `PronunciationResultItem`과 동일하게 camelCase로 동기화
 * (`FE/bareunbaleum/features/speech/types/pronunciation-result.ts`).
 */
data class SaveBookmarkRequest(
    val original: String,
    val standardPronunciation: String,
    val userPronunciation: String,
    val feedback: List<FeedbackItem>,
    val phonemeResults: List<PhonemeResultItem>? = null,
    val recognizedText: String? = null,
    val notice: NoticeItem? = null,
    /**
     * Track 2 — speech-worker A/B bucket label echoed by FE/ai-service so
     * core-service can persist it on UserPractice.ab_bucket. Values: "A" /
     * "B" / "off". null for legacy clients or pre-rollout requests.
     */
    val abBucket: String? = null,
)

data class FeedbackItem(
    val type: String,
    val content: String,
)

/** WS0 contract — 음소 단위 진단 한 건. FE/TS의 `PhonemeResult`와 1:1 동기화. */
data class PhonemeResultItem(
    val canonical: String,
    val realized: String? = null,
    val isCorrect: Boolean,
    val syllableIndex: Int,
    val errorForm: String? = null,
    val l1Signature: String? = null,
    /** P1.8 — ASR posterior (0.0–1.0). FE renders "확신 낮음" chip when < 0.55. null = legacy. */
    val posterior: Double? = null,
)

/** WS0 contract — utterance-level 안내. FE/TS의 `ReadingPerformanceNotice`와 동기화. */
data class NoticeItem(
    val type: String,
    val message: String,
)

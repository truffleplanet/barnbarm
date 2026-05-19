package com.barnbarm.coreservice.domain.speech.dto.request

/**
 * P2.11 — retry-aware bookmark 업데이트 요청.
 *
 * 사용자가 같은 문장을 "다시 풀기"하여 새 분석 결과가 나왔을 때, 기존 북마크의
 * 최신 시도(`userPronunciation`, `feedback`, `phonemeResults`, `recognizedText`,
 * `notice`)를 갱신하고 직전 발음을 `previousUserPronunciation`으로 백업한다.
 *
 * SaveBookmarkRequest와 동일 키 구조(camelCase) — FE에서 동일 페이로드를 재사용 가능.
 * `original` / `standardPronunciation`은 갱신 대상이 아니므로 받지 않음 (북마크 식별은
 * path param `id`로 처리).
 */
data class RetryAttemptRequest(
    val userPronunciation: String,
    val feedback: List<FeedbackItem>,
    val phonemeResults: List<PhonemeResultItem>? = null,
    val recognizedText: String? = null,
    val notice: NoticeItem? = null,
    /**
     * Track 2 — speech-worker A/B bucket label for this retry attempt.
     * UserPractice.abBucket is overwritten so retried-into-a-different-bucket
     * rows reflect the most recent attempt's policy, matching how
     * feedbackJson/userPronunciation are already retry-mutable.
     */
    val abBucket: String? = null,
)

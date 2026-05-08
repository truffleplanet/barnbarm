package com.barnbarm.coreservice.domain.speech.dto.request

data class SaveBookmarkRequest(
    val original: String,
    val standardPronunciation: String,
    val userPronunciation: String,
    val feedback: List<FeedbackItem>,
)

data class FeedbackItem(
    val type: String,
    val content: String,
)

package com.barnbarm.coreservice.domain.speech.dto.request

data class SaveBookmarkRequest(
    val type: String,
    val original: String,
    val standardPronunciation: String,
    val userPronunciation: String,
    val content: String,
)

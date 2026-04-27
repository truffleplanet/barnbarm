package com.barnbarm.coreservice.domain.pronunciation.dto.response

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "유형 별 조회 응답")
data class PronunciationResponse (
    @Schema(description = "데이터셋의 식별자")
    val datasetId: Long,

    @Schema(description = "원문", example = "신라")
    val originalText: String,

    @Schema(description = "표준발음", example = "실라")
    val pronunciation: String,
)
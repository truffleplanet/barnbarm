package com.barnbarm.coreservice.domain.pronunciation.controller

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.domain.pronunciation.service.PronunciationService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController

@Tag(name = "Pronunciation", description = "발음 연습 API")
@RestController
@RequestMapping("/api/v1/pronunciations")
class PronunciationController(
    private val pronunciationService: PronunciationService
) {

    @Operation(summary = "발음 유형 별 데이터셋 조회")
    @GetMapping()
    fun getByCategory(
        @RequestParam pronunciationType: PronunciationType
    ) = pronunciationService.getByCategory(pronunciationType)
}
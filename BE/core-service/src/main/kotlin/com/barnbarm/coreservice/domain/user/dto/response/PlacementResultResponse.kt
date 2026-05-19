package com.barnbarm.coreservice.domain.user.dto.response

import com.barnbarm.coreservice.domain.common.Difficulty
import io.swagger.v3.oas.annotations.media.Schema

/**
 * P3.15 — placement test 결과 응답.
 *
 * POST /api/v1/users/placement 는 결과를 저장 후 즉시 같은 페이로드를 돌려준다.
 * GET /api/v1/users/placement 는 저장된 마지막 결과를 그대로 보여준다(미완료면 200 + null).
 */
@Schema(description = "placement test 결과")
data class PlacementResultResponse(
    @Schema(description = "산출된 학습 레벨", example = "INTERMEDIATE")
    val level: Difficulty,

    @Schema(description = "TOP 3 약점 L1 signature (빈도 내림차순)")
    val weakSignatures: List<WeakSignatureItem>,

    @Schema(
        description = "추천 시작 회화 카테고리 (ConversationCategory.label)",
        example = "소비",
    )
    val recommendedStartCategory: String,

    @Schema(description = "진단 완료 시각(ISO 8601)", example = "2026-05-18T15:00:00")
    val completedAt: String,
)

/**
 * placement 미완료 사용자에게 GET 으로 돌려주는 응답.
 * 미완료여도 200 OK + null 필드로 일관된 wrapper 를 유지한다.
 */
@Schema(description = "placement test 상태 조회")
data class PlacementStatusResponse(
    @Schema(description = "진단 완료 여부", example = "true")
    val placementCompleted: Boolean,

    @Schema(description = "산출된 학습 레벨. 미완료면 null.", example = "INTERMEDIATE")
    val level: Difficulty? = null,

    @Schema(description = "TOP 3 약점 L1 signature. 미완료면 null.")
    val weakSignatures: List<WeakSignatureItem>? = null,

    @Schema(description = "추천 시작 회화 카테고리. 미완료면 null.")
    val recommendedStartCategory: String? = null,

    @Schema(description = "진단 완료 시각(ISO 8601). 미완료면 null.")
    val completedAt: String? = null,
)

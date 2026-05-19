package com.barnbarm.coreservice.domain.user.controller

import com.barnbarm.coreservice.domain.user.dto.request.PlacementSubmitRequest
import com.barnbarm.coreservice.domain.user.dto.response.PlacementResultResponse
import com.barnbarm.coreservice.domain.user.dto.response.PlacementStatusResponse
import com.barnbarm.coreservice.domain.user.service.PlacementService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.ExampleObject
import io.swagger.v3.oas.annotations.media.Schema
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

/**
 * P3.15 — placement test 엔드포인트.
 *
 * 별도 placement controller 로 분리한 이유:
 *   UserController 가 이미 출석/내정보/프로필이미지로 비대해져 있어 placement 도메인을
 *   추가로 얹으면 SRP 가 깨진다. 또한 placement 는 향후 재진단/단계별 분기 등 자체
 *   라이프사이클을 가질 가능성이 높아 별도 controller-service 쌍이 깔끔하다.
 */
@Tag(name = "Placement", description = "P3.15 placement test API")
@RestController
@RequestMapping("/api/v1/users/placement")
class PlacementController(
    private val placementService: PlacementService,
) {

    @Operation(
        summary = "placement test 결과 제출",
        description = "5~7 문장의 발음 분석 결과를 받아 학습자 레벨과 약점 시그니처를 산출해 저장하고 반환한다.",
    )
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "제출 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = PlacementResultResponse::class))],
        ),
        ApiResponse(
            responseCode = "400", description = "입력 검증 실패 (문장 수 부족/초과 또는 중복)",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"INVALID_INPUT","message":"잘못된 입력값입니다."}""")],
            )],
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"USER_NOT_FOUND","message":"존재하지 않는 유저입니다."}""")],
            )],
        ),
    )
    @PostMapping
    fun submitPlacement(
        authentication: Authentication,
        @RequestBody request: PlacementSubmitRequest,
    ): PlacementResultResponse =
        placementService.submit(authentication.currentUserId(), request)

    @Operation(
        summary = "placement test 상태 조회",
        description = "현재 사용자의 placement 완료 여부와, 완료된 경우 결과를 반환한다.",
    )
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "조회 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = PlacementStatusResponse::class))],
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"USER_NOT_FOUND","message":"존재하지 않는 유저입니다."}""")],
            )],
        ),
    )
    @GetMapping
    fun getPlacementStatus(authentication: Authentication): PlacementStatusResponse =
        placementService.getStatus(authentication.currentUserId())

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()
}

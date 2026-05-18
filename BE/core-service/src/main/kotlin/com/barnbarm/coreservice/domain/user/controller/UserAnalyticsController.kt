package com.barnbarm.coreservice.domain.user.controller

import com.barnbarm.coreservice.domain.user.dto.response.UserAnalyticsResponse
import com.barnbarm.coreservice.domain.user.service.UserAnalyticsService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.ExampleObject
import io.swagger.v3.oas.annotations.media.Schema
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

/**
 * P2.9 — 학습 분석 마이페이지 종합 통계 API.
 *
 * 단일 GET endpoint 로 충분 (모든 카드가 한 응답으로 채워진다). 인증 필수.
 * 응답 wrapper 는 ``ResponseWrappingAdvice`` 가 자동으로 ``ApiResponse`` 로 감싸므로
 * 컨트롤러는 raw DTO 만 돌려준다 (기존 UserController 동일 패턴).
 */
@Tag(name = "UserAnalytics", description = "학습 분석 마이페이지 API")
@RestController
@RequestMapping("/api/v1/users/analytics")
class UserAnalyticsController(
    private val userAnalyticsService: UserAnalyticsService,
) {

    @Operation(summary = "내 학습 분석 통계 조회")
    @ApiResponses(
        ApiResponse(
            responseCode = "200",
            description = "조회 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = UserAnalyticsResponse::class))],
        ),
        ApiResponse(
            responseCode = "404",
            description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"USER_NOT_FOUND","message":"존재하지 않는 유저입니다."}""")],
            )],
        ),
    )
    @GetMapping
    fun getAnalytics(authentication: Authentication): UserAnalyticsResponse =
        userAnalyticsService.getAnalytics(authentication.currentUserId())

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()
}

package com.barnbarm.coreservice.domain.user.controller

import com.barnbarm.coreservice.domain.user.dto.request.UserUpdateRequest
import com.barnbarm.coreservice.domain.user.dto.response.UserInfoResponse
import com.barnbarm.coreservice.domain.user.service.UserService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.Schema
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PatchMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

@Tag(name = "User", description = "사용자 API")
@RestController
@RequestMapping("/api/v1/users")
class UserController(
    private val userService: UserService,
) {

    @Operation(summary = "내 정보 조회")
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "조회 성공",
            content = [Content(
                mediaType = "application/json",
                schema = Schema(implementation = UserInfoResponse::class)
            )]
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(mediaType = "application/json")]
        ),
    )
    @GetMapping
    fun getMyInfo(authentication: Authentication) =
        userService.getMyInfo(authentication.currentUserId())

    @Operation(summary = "내 정보 수정")
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "수정 성공",
            content = [Content(
                mediaType = "application/json",
                schema = Schema(implementation = UserInfoResponse::class)
            )]
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(mediaType = "application/json")]
        ),
    )
    @PatchMapping
    fun updateMyInfo(
        authentication: Authentication,
        @RequestBody request: UserUpdateRequest,
    ) = userService.updateMyInfo(authentication.currentUserId(), request)

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()
}

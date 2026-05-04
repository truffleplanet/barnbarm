package com.barnbarm.coreservice.domain.auth.controller

import com.barnbarm.coreservice.domain.auth.dto.request.LoginRequest
import com.barnbarm.coreservice.domain.auth.dto.request.SignupRequest
import com.barnbarm.coreservice.domain.auth.dto.response.LoginResponse
import com.barnbarm.coreservice.domain.auth.service.AuthService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.Parameter
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.ExampleObject
import io.swagger.v3.oas.annotations.media.Schema
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.http.HttpStatus
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestHeader
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@Tag(name = "Auth", description = "인증 API")
@RestController
@RequestMapping("/api/v1/auth")
class AuthController(
        private val authService: AuthService,
) {

    @Operation(summary = "회원가입")
    @ApiResponses(
            ApiResponse(responseCode = "204", description = "회원가입 성공"),
            ApiResponse(
                    responseCode = "409",
                    description = "이미 사용 중인 이메일",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"DUPLICATE_EMAIL","message":"이미 사용 중인 이메일입니다."}"""
                                                            )]
                                    )]
            ),
    )
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/signup")
    fun signup(@RequestBody request: SignupRequest) = authService.signup(request)

    @Operation(summary = "로그인")
    @ApiResponses(
            ApiResponse(
                    responseCode = "200",
                    description = "로그인 성공",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            schema = Schema(implementation = LoginResponse::class)
                                    )]
            ),
            ApiResponse(
                    responseCode = "401",
                    description = "이메일 또는 비밀번호 불일치",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"INVALID_CREDENTIALS","message":"이메일 또는 비밀번호가 올바르지 않습니다."}"""
                                                            )]
                                    )]
            ),
            ApiResponse(
                    responseCode = "403",
                    description = "탈퇴한 계정",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"DEACTIVATED_ACCOUNT","message":"탈퇴한 계정입니다."}"""
                                                            )]
                                    )]
            ),
    )
    @PostMapping("/login")
    fun login(@RequestBody request: LoginRequest) = authService.login(request)

    @Operation(summary = "로그아웃")
    @ApiResponses(
            ApiResponse(responseCode = "204", description = "로그아웃 성공"),
            ApiResponse(
                    responseCode = "401",
                    description = "유효하지 않은 토큰",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"INVALID_TOKEN","message":"유효하지 않은 토큰입니다."}"""
                                                            )]
                                    )]
            ),
    )
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/logout")
    fun logout(authentication: Authentication) = authService.logout(authentication.currentUserId())

    @Operation(summary = "회원탈퇴")
    @ApiResponses(
            ApiResponse(responseCode = "204", description = "회원탈퇴 성공"),
            ApiResponse(
                    responseCode = "401",
                    description = "유효하지 않은 토큰",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"INVALID_TOKEN","message":"유효하지 않은 토큰입니다."}"""
                                                            )]
                                    )]
            ),
    )
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/inactive")
    fun inactive(authentication: Authentication) =
            authService.inactive(authentication.currentUserId())

    @Operation(summary = "토큰 재발급")
    @ApiResponses(
            ApiResponse(
                    responseCode = "200",
                    description = "토큰 재발급 성공",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            schema = Schema(implementation = LoginResponse::class)
                                    )]
            ),
            ApiResponse(
                    responseCode = "401",
                    description = "유효하지 않은 리프레시 토큰",
                    content =
                            [
                                    Content(
                                            mediaType = "application/json",
                                            examples =
                                                    [
                                                            ExampleObject(
                                                                    value =
                                                                            """{"isSuccess":false,"code":"INVALID_TOKEN","message":"유효하지 않은 토큰입니다."}"""
                                                            )]
                                    )]
            ),
    )
    @PostMapping("/refresh")
    fun refresh(
            authentication: Authentication,
            @Parameter(hidden = true) @RequestHeader("Authorization") authorization: String,
    ) = authService.refresh(authentication.currentUserId(), authorization.removePrefix("Bearer "))

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()
}

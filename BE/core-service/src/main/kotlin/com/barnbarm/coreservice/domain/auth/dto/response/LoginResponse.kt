package com.barnbarm.coreservice.domain.auth.dto.response

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "로그인/토큰 재발급 응답")
data class LoginResponse(
    @Schema(description = "액세스 토큰", example = "eyJhbGciOiJIUzI1NiJ9...")
    val accessToken: String,

    @Schema(description = "리프레시 토큰", example = "eyJhbGciOiJIUzI1NiJ9...")
    val refreshToken: String,
)

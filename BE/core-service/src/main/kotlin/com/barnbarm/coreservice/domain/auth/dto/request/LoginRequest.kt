package com.barnbarm.coreservice.domain.auth.dto.request

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "로그인 요청")
data class LoginRequest(
    @Schema(description = "이메일", example = "user@example.com")
    val email: String,

    @Schema(description = "비밀번호", example = "password1234!")
    val password: String,
)

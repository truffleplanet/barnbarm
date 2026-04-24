package com.barnbarm.coreservice.domain.auth.dto.request

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "회원가입 요청")
data class SignupRequest(
    @Schema(description = "이메일", example = "user@example.com")
    val email: String,

    @Schema(description = "닉네임", example = "홍길동")
    val nickname: String,

    @Schema(description = "비밀번호", example = "password1234!")
    val password: String,

    @Schema(description = "국가 코드 (일본 | 중국 | 베트남)", example = "일본", nullable = true)
    val nationalCode: String?,
)

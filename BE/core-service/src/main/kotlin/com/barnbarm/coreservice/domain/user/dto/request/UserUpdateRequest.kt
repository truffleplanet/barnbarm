package com.barnbarm.coreservice.domain.user.dto.request

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "사용자 정보 수정 요청")
data class UserUpdateRequest(
    @Schema(description = "닉네임", example = "홍길동")
    val nickname: String,
)

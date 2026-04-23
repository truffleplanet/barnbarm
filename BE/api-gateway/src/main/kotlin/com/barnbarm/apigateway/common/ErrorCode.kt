package com.barnbarm.apigateway.common

import org.springframework.http.HttpStatus

enum class ErrorCode(
    val status: Int,
    val code: String,
    val message: String,
) {
    UNAUTHORIZED(HttpStatus.UNAUTHORIZED.value(), "UNAUTHORIZED", "인증이 필요합니다."),
}

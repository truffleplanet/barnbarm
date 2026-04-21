package com.barnbarm.coreservice.global.response

import org.springframework.http.ResponseEntity

data class ErrorResponse(
    val isSuccess: Boolean = false,
    val code: String,
    val message: String,
) {
    companion object {
        fun of(baseCode: BaseCode): ResponseEntity<ErrorResponse> =
            ResponseEntity.status(baseCode.httpStatus)
                .body(ErrorResponse(code = baseCode.code, message = baseCode.message))
    }
}
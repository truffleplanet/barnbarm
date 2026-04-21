package com.barnbarm.coreservice.global.response

import org.springframework.http.ResponseEntity

data class ApiResponse<T>(
    val isSuccess: Boolean,
    val code: Int,
    val message: String?,
    val result: T?,
) {
    companion object {
        fun <T> success(data: T?): ResponseEntity<ApiResponse<T?>> =
            ResponseEntity.ok(ApiResponse(true, 200, "요청에 성공하였습니다.", data))

        fun success(): ResponseEntity<ApiResponse<Void?>> =
            ResponseEntity.noContent().build()

        fun <T> success(code: Int, message: String, data: T?): ResponseEntity<ApiResponse<T?>> =
            ResponseEntity.status(code).body(ApiResponse(true, code, message, data))

        fun fail(code: BaseCode): ApiResponse<Void?> =
            ApiResponse(false, code.httpStatus, code.message, null)

        fun fail(code: Int, message: String): ApiResponse<Void?> =
            ApiResponse(false, code, message, null)
    }
}

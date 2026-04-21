package com.barnbarm.coreservice.global.response

import io.swagger.v3.oas.annotations.Hidden
import org.springframework.http.MediaType
import org.springframework.http.ResponseEntity
import org.springframework.http.converter.HttpMessageConverter
import org.springframework.lang.Nullable
import org.springframework.web.bind.annotation.RestControllerAdvice
import org.springframework.web.servlet.mvc.method.annotation.ResponseBodyAdvice
import org.springframework.core.MethodParameter
import org.springframework.http.server.ServerHttpRequest
import org.springframework.http.server.ServerHttpResponse

@Hidden
@RestControllerAdvice
class ResponseWrappingAdvice : ResponseBodyAdvice<Any> {

    companion object {
        private val EXCLUDED_PATHS = listOf("/v3/api-docs", "/swagger-ui", "/api-docs")
    }

    override fun supports(returnType: MethodParameter, converterType: Class<out HttpMessageConverter<*>>): Boolean =
        !ResponseEntity::class.java.isAssignableFrom(returnType.parameterType)
                && !String::class.java.isAssignableFrom(returnType.parameterType)
                && !ApiResponse::class.java.isAssignableFrom(returnType.parameterType)

    @Nullable
    override fun beforeBodyWrite(
        @Nullable body: Any?,
        returnType: MethodParameter,
        selectedContentType: MediaType,
        selectedConverterType: Class<out HttpMessageConverter<*>>,
        request: ServerHttpRequest,
        response: ServerHttpResponse,
    ): Any? {
        if (EXCLUDED_PATHS.any { request.uri.path.startsWith(it) }) return body
        if (body is ApiResponse<*>) return body
        if (body == null) return null

        return ApiResponse(isSuccess = true, code = 200, message = "요청에 성공하였습니다.", result = body)
    }
}
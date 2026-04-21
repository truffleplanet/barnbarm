package com.barnbarm.coreservice.global.exception

import com.barnbarm.coreservice.global.response.ErrorCode
import com.barnbarm.coreservice.global.response.ErrorResponse
import com.barnbarm.coreservice.global.logging.LogUtils
import io.swagger.v3.oas.annotations.Hidden
import jakarta.servlet.http.HttpServletRequest
import org.springframework.http.ResponseEntity
import org.springframework.web.HttpRequestMethodNotSupportedException
import org.springframework.web.bind.annotation.ExceptionHandler
import org.springframework.web.bind.annotation.RestControllerAdvice
import org.springframework.web.servlet.resource.NoResourceFoundException

@Hidden
@RestControllerAdvice
class GlobalExceptionHandler(
    private val logUtils: LogUtils,
) {

    @ExceptionHandler(BusinessException::class)
    fun handleBusiness(e: BusinessException, request: HttpServletRequest?): ResponseEntity<ErrorResponse> {
        logUtils.error(e, request)
        return ErrorResponse.of(e.baseCode)
    }

    @ExceptionHandler(ResourceNotFoundException::class)
    fun handleNotFound(e: ResourceNotFoundException, request: HttpServletRequest): ResponseEntity<ErrorResponse> {
        val path = request.requestURI

        if (path.startsWith("/v3/api-docs") ||
            path.startsWith("/swagger-ui") ||
            path.startsWith("/swagger-resources")
        ) {
            throw e
        }

        logUtils.error(e, request)
        return ErrorResponse.of(e.baseCode)
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException::class)
    fun handleMethodNotSupported(
        e: HttpRequestMethodNotSupportedException,
        request: HttpServletRequest,
    ): ResponseEntity<ErrorResponse> {
        logUtils.warn(
            "Invalid HTTP Method: {} {} (supported: {})",
            request.method,
            request.requestURI,
            e.supportedHttpMethods,
        )
        return ErrorResponse.of(ErrorCode.METHOD_NOT_ALLOWED)
    }

    @ExceptionHandler(NoResourceFoundException::class)
    fun handleNoResourceFound(e: NoResourceFoundException, request: HttpServletRequest): ResponseEntity<ErrorResponse> {
        logUtils.warn("Resource Not Found: {} {}", request.method, request.requestURI)
        return ErrorResponse.of(ErrorCode.RESOURCE_NOT_FOUND)
    }

    @ExceptionHandler(Exception::class)
    fun handleException(e: Exception?, request: HttpServletRequest?): ResponseEntity<ErrorResponse> {
        logUtils.error(e, request)
        return ErrorResponse.of(ErrorCode.INTERNAL_SERVER_ERROR)
    }
}
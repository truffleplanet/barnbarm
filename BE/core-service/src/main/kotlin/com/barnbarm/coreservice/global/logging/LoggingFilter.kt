package com.barnbarm.coreservice.global.logging

import com.fasterxml.jackson.databind.ObjectMapper
import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.MDC
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter
import org.springframework.web.util.ContentCachingRequestWrapper
import org.springframework.web.util.ContentCachingResponseWrapper
import java.nio.charset.StandardCharsets
import java.util.Base64

@Component
class LoggingFilter(
    private val logUtils: LogUtils,
) : OncePerRequestFilter() {
    private val objectMapper = ObjectMapper()

    companion object {
        private val SKIP_PATHS = listOf(
            "/swagger-ui",
            "/test",
            "/swagger-ui.html",
            "/v3/api-docs",
            "/actuator/prometheus"
        )
    }

    override fun doFilterInternal(
        request: HttpServletRequest,
        response: HttpServletResponse,
        filterChain: FilterChain
    ) {
        val start = System.currentTimeMillis()

        MDC.put("requestMethod", request.method)
        MDC.put("requestPath", request.requestURI)
        MDC.put("clientIp", request.clientIp)
        MDC.put("userAgent", request.getHeader("User-Agent") ?: "-")
        MDC.put("userId", request.extractUserId())

        val requestWrapper = ContentCachingRequestWrapper(request)
        val responseWrapper = ContentCachingResponseWrapper(response)

        try {
            logRequest(requestWrapper)
            filterChain.doFilter(requestWrapper, responseWrapper)
        } catch (e: Exception) {
            MDC.put("errorType", e.javaClass.simpleName)
            MDC.put("errorMessage", e.message)
            logUtils.error(e, requestWrapper)
            throw e
        } finally {
            val tookMs = System.currentTimeMillis() - start

            MDC.put("responseStatus", responseWrapper.status.toString())
            MDC.put("duration_ms", tookMs.toString())

            logResponse(responseWrapper, tookMs)
            responseWrapper.copyBodyToResponse()

            MDC.remove("requestMethod")
            MDC.remove("requestPath")
            MDC.remove("clientIp")
            MDC.remove("userAgent")
            MDC.remove("userId")
            MDC.remove("responseStatus")
            MDC.remove("duration_ms")
            MDC.remove("errorType")
            MDC.remove("errorMessage")
        }
    }

    override fun shouldNotFilter(request: HttpServletRequest): Boolean =
        SKIP_PATHS.any { request.servletPath.startsWith(it) }

    private fun logRequest(request: HttpServletRequest) {
        val query = request.queryString?.let { "?$it" } ?: ""
        logUtils.info("[REQ] {} {}{}", request.method, request.requestURI, query)
    }

    private fun logResponse(responseWrapper: ContentCachingResponseWrapper, tookMs: Long) {
        logUtils.info("[RES] status={} took={}ms", responseWrapper.status, tookMs)

        val body = responseWrapper.contentAsByteArray
        if (body.isNotEmpty()) {
            val bodyString = String(body, StandardCharsets.UTF_8)
                .let { if (it.length > 2000) it.take(2000) + "...(omission)" else it }
            logUtils.debug("[RES-BODY] {}", bodyString)
        }
    }

    private fun HttpServletRequest.extractUserId(): String {
        val token = getHeader("Authorization")
            ?.takeIf { it.startsWith("Bearer ") }
            ?.substring(7)
            ?: return "anonymous"

        return runCatching {
            val parts = token.split(".")
            require(parts.size == 3)
            val payload = String(Base64.getUrlDecoder().decode(parts[1]))
            objectMapper.readTree(payload)
                .get("sub")?.asText() ?: "anonymous"
        }.getOrDefault("anonymous")
    }

    private val HttpServletRequest.clientIp: String
        get() {
            val xff = getHeader("X-Forwarded-For")
            return if (!xff.isNullOrBlank()) xff.split(",")[0].trim()
            else remoteAddr
        }
}

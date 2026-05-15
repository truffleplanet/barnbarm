package com.barnbarm.coreservice.global.logging

import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
import org.slf4j.MDC
import org.springframework.core.Ordered
import org.springframework.core.annotation.Order
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter
import java.util.UUID

/**
 * LS2 — requestId 수신 / MDC 주입 필터 (core-service 방어적 발급).
 *
 * api-gateway 가 ``X-Request-Id`` 헤더를 downstream 에 전파하므로 통상적으로
 * 헤더가 들어온다. 없거나 형식 위배 시 방어적으로 신규 발급 + WARN 로그.
 *
 * ``@Order(Ordered.HIGHEST_PRECEDENCE)`` — LoggingFilter 및 GatewayAuthenticationFilter보다
 * 먼저 실행해 모든 로그 라인에 requestId 가 포함되도록 보장.
 *
 * logging-contracts §1.3 준수.
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
class MdcRequestIdFilter : OncePerRequestFilter() {

    private val log = LoggerFactory.getLogger(MdcRequestIdFilter::class.java)

    companion object {
        const val HEADER_NAME = "X-Request-Id"
        const val MDC_KEY = "requestId"
        const val MAX_LENGTH = 64

        // ASCII alphanum / hyphen / underscore — contracts §1.1 형식 제한
        private val ALLOWED_PATTERN = Regex("^[A-Za-z0-9_\\-]+$")

        fun isValid(value: String?): Boolean {
            if (value.isNullOrEmpty()) return false
            if (value.length > MAX_LENGTH) return false
            return ALLOWED_PATTERN.matches(value)
        }
    }

    override fun doFilterInternal(
        request: HttpServletRequest,
        response: HttpServletResponse,
        filterChain: FilterChain,
    ) {
        val incoming = request.getHeader(HEADER_NAME)
        val requestId: String = when {
            incoming == null -> UUID.randomUUID().toString()
            isValid(incoming) -> incoming
            else -> {
                val regenerated = UUID.randomUUID().toString()
                // 위배 시 흔적 (contracts §1.2)
                log.warn(
                    "received malformed X-Request-Id, regenerated received={} requestId={}",
                    incoming.take(MAX_LENGTH),
                    regenerated,
                )
                regenerated
            }
        }

        MDC.put(MDC_KEY, requestId)
        response.setHeader(HEADER_NAME, requestId)

        try {
            filterChain.doFilter(request, response)
        } finally {
            MDC.remove(MDC_KEY)
        }
    }
}

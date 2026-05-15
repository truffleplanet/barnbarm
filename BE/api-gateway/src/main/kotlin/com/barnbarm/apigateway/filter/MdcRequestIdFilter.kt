package com.barnbarm.apigateway.filter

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
 * LS2 — requestId 발급 / MDC 주입 필터 (api-gateway 진입 지점).
 *
 * 외부 클라이언트로부터 ``X-Request-Id`` 헤더를 받아 형식 검증 후 MDC 에 ``requestId`` 로 저장.
 * 형식 위배 시 신규 UUIDv4 발급 + WARN 로그. 응답 헤더에 echo.
 * Spring Cloud Gateway routing 이 요청 헤더를 그대로 downstream(core-service)에 전달하므로
 * ``X-Request-Id`` 는 gateway → core-service 로 자동 propagate 된다.
 *
 * ``@Order(Ordered.HIGHEST_PRECEDENCE)`` — 다른 모든 필터보다 먼저 실행해 MDC 를 채워야 함.
 * 의존 필터 순서: MdcRequestIdFilter(HIGHEST) → JwtAuthenticationFilter → MultipartLoggingFilter(HIGHEST+10)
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

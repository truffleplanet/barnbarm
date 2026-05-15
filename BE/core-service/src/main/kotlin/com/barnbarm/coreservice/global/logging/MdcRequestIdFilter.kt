package com.barnbarm.coreservice.global.logging

import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
import org.slf4j.MDC
import org.springframework.web.filter.OncePerRequestFilter
import java.util.UUID

/**
 * LS0 stub — see ``AI/docs/logging-contracts.md``.
 *
 * 헤더 ``X-Request-Id`` 가 있고 형식이 통과하면 그대로 MDC 에 set,
 * 없거나 위배하면 신규 UUIDv4 발급. 응답 헤더에 echo.
 *
 * 본 stub 은 컴파일 통과만 보장한다. ``@Component`` 등록 / Bean order /
 * application*.yaml 와 logback-spring.xml 와의 연동은 **LS2** 가 수행한다.
 *
 * api-gateway 와 core-service 양쪽 모두 ``spring-cloud-starter-gateway-server-webmvc`` /
 * ``spring-boot-starter-web`` 의 **servlet** 스택을 사용하므로 ``OncePerRequestFilter``
 * 공통 사용 (WebFlux 아님).
 */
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

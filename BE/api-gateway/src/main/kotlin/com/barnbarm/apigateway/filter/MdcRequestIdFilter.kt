package com.barnbarm.apigateway.filter

import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
import org.slf4j.MDC
import org.springframework.core.Ordered
import org.springframework.core.annotation.Order
import org.springframework.web.filter.OncePerRequestFilter
import java.util.UUID

/**
 * LS0 stub — see ``AI/docs/logging-contracts.md``.
 *
 * 외부 클라이언트 진입 지점. 헤더 ``X-Request-Id`` 가 있고 형식 통과하면 채택,
 * 없거나 위배하면 신규 UUIDv4 발급. 응답 헤더에 echo + downstream(core-service)
 * 호출 시 헤더 유지 (Spring Cloud Gateway routing 이 헤더를 자동 전파).
 *
 * 본 stub 은 컴파일 통과만 보장한다. ``@Component`` / ``@Order`` 활성화,
 * application*.yaml 등록, downstream 헤더 전파 확인은 **LS2** 가 수행한다.
 *
 * api-gateway 는 ``spring-cloud-starter-gateway-server-webmvc`` 의 **servlet**
 * 스택 (WebFlux 아님) — ``OncePerRequestFilter`` 사용 가능.
 */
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

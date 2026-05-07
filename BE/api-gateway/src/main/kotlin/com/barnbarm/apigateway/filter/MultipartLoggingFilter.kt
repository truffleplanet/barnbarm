package com.barnbarm.apigateway.filter

import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
import org.springframework.core.Ordered
import org.springframework.core.annotation.Order
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter

@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
class MultipartLoggingFilter : OncePerRequestFilter() {

    private val log = LoggerFactory.getLogger(MultipartLoggingFilter::class.java)

    override fun doFilterInternal(
        request: HttpServletRequest,
        response: HttpServletResponse,
        filterChain: FilterChain
    ) {
        val contentType = request.contentType
        if (contentType?.startsWith("multipart/form-data") == true) {
            log.info(
                "MultipartLoggingFilter inbound | {} {} | content-type={} | content-length={}",
                request.method, request.requestURI, contentType, request.contentLengthLong,
            )
        }
        filterChain.doFilter(request, response)
    }
}

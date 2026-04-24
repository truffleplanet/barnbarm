package com.barnbarm.apigateway.filter

import com.barnbarm.apigateway.jwt.JwtProvider
import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletRequestWrapper
import jakarta.servlet.http.HttpServletResponse
import org.springframework.http.HttpHeaders
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.core.authority.SimpleGrantedAuthority
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter
import java.util.Collections

@Component
class JwtAuthenticationFilter(
    private val jwtProvider: JwtProvider,
) : OncePerRequestFilter() {

    override fun doFilterInternal(
        request: HttpServletRequest,
        response: HttpServletResponse,
        chain: FilterChain,
    ) {
        val token = extractToken(request)
        if (token != null) {
            try {
                val claims = jwtProvider.parse(token)
                val auth = UsernamePasswordAuthenticationToken(
                    claims.userId,
                    null,
                    listOf(SimpleGrantedAuthority("ROLE_${claims.role}")),
                )
                SecurityContextHolder.getContext().authentication = auth

                val mutatedRequest = MutableHttpServletRequest(request).apply {
                    addHeader("X-User-Id", claims.userId.toString())
                    addHeader("X-User-Role", claims.role)
                    addHeader("X-User-Email", claims.email)
                }
                chain.doFilter(mutatedRequest, response)
                return
            } catch (e: Exception) {
                SecurityContextHolder.clearContext()
            }
        }

        chain.doFilter(request, response)
    }

    private fun extractToken(request: HttpServletRequest): String? {
        val header = request.getHeader(HttpHeaders.AUTHORIZATION) ?: return null
        if (!header.startsWith("Bearer ")) return null
        return header.removePrefix("Bearer ")
    }
}

private class MutableHttpServletRequest(request: HttpServletRequest) : HttpServletRequestWrapper(request) {
    private val customHeaders = HashMap<String, String>()

    fun addHeader(name: String, value: String) {
        customHeaders[name] = value
    }

    override fun getHeader(name: String): String? =
        customHeaders[name] ?: super.getHeader(name)

    override fun getHeaderNames(): java.util.Enumeration<String> {
        val names = customHeaders.keys.toMutableList()
        names.addAll(super.getHeaderNames().toList())
        return Collections.enumeration(names)
    }

    override fun getHeaders(name: String): java.util.Enumeration<String> =
        customHeaders[name]?.let { Collections.enumeration(listOf(it)) }
            ?: super.getHeaders(name)
}

package com.barnbarm.apigateway.filter

import com.barnbarm.apigateway.jwt.JwtProvider
import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.springframework.http.HttpHeaders
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.core.authority.SimpleGrantedAuthority
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter

const val ATTR_USER_ID = "X-User-Id"
const val ATTR_USER_ROLE = "X-User-Role"
const val ATTR_USER_EMAIL = "X-User-Email"
const val ATTR_USER_NATIONAL_CODE = "X-User-NationalCode"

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
                request.setAttribute(ATTR_USER_ID, claims.userId.toString())
                request.setAttribute(ATTR_USER_ROLE, claims.role)
                request.setAttribute(ATTR_USER_EMAIL, claims.email)
                if (claims.nationalCode != null) {
                    request.setAttribute(ATTR_USER_NATIONAL_CODE, claims.nationalCode)
                }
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

    override fun shouldNotFilter(request: HttpServletRequest): Boolean {
        val path = request.requestURI

        return path == "/api/v1/auth/signup" ||
                path == "/api/v1/auth/login" ||
                path.startsWith("/swagger-ui") ||
                path.startsWith("/v3/api-docs") ||
                path == "/actuator/health" ||
                path == "/actuator/prometheus" ||
                request.method == "OPTIONS"
    }
}

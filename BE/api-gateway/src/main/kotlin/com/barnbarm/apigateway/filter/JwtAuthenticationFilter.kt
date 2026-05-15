package com.barnbarm.apigateway.filter

import com.barnbarm.apigateway.jwt.JwtProvider
import io.jsonwebtoken.ExpiredJwtException
import io.jsonwebtoken.MalformedJwtException
import io.jsonwebtoken.security.SecurityException
import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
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

    private val log = LoggerFactory.getLogger(JwtAuthenticationFilter::class.java)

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
            } catch (e: ExpiredJwtException) {
                // contracts §4.2 WARN: 자동 복구 가능 (인증 실패, 재로그인 유도)
                log.warn(
                    "JWT expired userId={} path={}",
                    e.claims?.subject,
                    request.requestURI,
                )
                SecurityContextHolder.clearContext()
            } catch (e: SecurityException) {
                // 서명 검증 실패 — 위변조 가능성
                log.warn(
                    "JWT signature invalid path={} reason={}",
                    request.requestURI,
                    e.message,
                )
                SecurityContextHolder.clearContext()
            } catch (e: MalformedJwtException) {
                // 형식 불량 토큰
                log.warn(
                    "JWT malformed path={} reason={}",
                    request.requestURI,
                    e.message,
                )
                SecurityContextHolder.clearContext()
            } catch (e: Exception) {
                // 그 외 미분류 JWT 오류 — 원인 확인 필요
                log.warn(
                    "JWT parse failed (unclassified) path={} reason={}",
                    request.requestURI,
                    e.message,
                    e,
                )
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

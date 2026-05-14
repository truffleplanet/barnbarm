package com.barnbarm.coreservice.global.jwt

import io.jsonwebtoken.Jwts
import io.jsonwebtoken.io.Decoders
import io.jsonwebtoken.security.Keys
import org.springframework.beans.factory.annotation.Value
import org.springframework.stereotype.Component
import java.util.Date
import javax.crypto.SecretKey

@Component
class JwtProvider(
    @Value("\${jwt.secret}") private val secret: String,
    @Value("\${jwt.access-token-expiration}") private val accessTokenExpiration: Long,
    @Value("\${jwt.refresh-token-expiration}") private val refreshTokenExpiration: Long,
) {

    private val signingKey: SecretKey by lazy { Keys.hmacShaKeyFor(Decoders.BASE64.decode(secret)) }

    fun generateAccessToken(userId: Long, email: String, role: String, nationalCode: String?): String =
        buildToken(userId, email, role, nationalCode, accessTokenExpiration)

    fun generateRefreshToken(userId: Long, email: String, role: String, nationalCode: String?): String =
        buildToken(userId, email, role, nationalCode, refreshTokenExpiration)

    fun getRefreshTokenExpiration(): Long = refreshTokenExpiration

    private fun buildToken(userId: Long, email: String, role: String, nationalCode: String?, expiration: Long): String {
        val now = Date()
        val builder = Jwts.builder()
            .subject(userId.toString())
            .claim("userId", userId)
            .claim("email", email)
            .claim("role", role)
            .issuedAt(now)
            .expiration(Date(now.time + expiration))
            .signWith(signingKey)
        if (nationalCode != null) {
            builder.claim("nationalCode", nationalCode)
        }
        return builder.compact()
    }
}

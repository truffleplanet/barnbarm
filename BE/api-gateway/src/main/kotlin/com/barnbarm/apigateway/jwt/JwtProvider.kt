package com.barnbarm.apigateway.jwt

import io.jsonwebtoken.Jwts
import io.jsonwebtoken.io.Decoders
import io.jsonwebtoken.security.Keys
import org.springframework.beans.factory.annotation.Value
import org.springframework.stereotype.Component
import javax.crypto.SecretKey

@Component
class JwtProvider(@Value("\${jwt.secret}") secret: String) {

    private val key: SecretKey = Keys.hmacShaKeyFor(Decoders.BASE64.decode(secret))

    fun parse(token: String): JwtClaims {
        val claims = Jwts.parser()
            .verifyWith(key)
            .build()
            .parseSignedClaims(token)
            .payload

        return JwtClaims(
            userId = claims["userId"].toString().toLong(),
            role = claims["role"].toString(),
            email = claims["email"].toString(),
            nationalCode = claims["nationalCode"]?.toString(),
        )
    }
}

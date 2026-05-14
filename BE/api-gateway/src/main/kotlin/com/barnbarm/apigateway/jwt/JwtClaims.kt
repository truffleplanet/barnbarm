package com.barnbarm.apigateway.jwt

data class JwtClaims(
    val userId: Long,
    val role: String,
    val email: String,
    val nationalCode: String?,
)

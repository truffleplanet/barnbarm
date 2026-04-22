package com.barnbarm.coreservice.domain.user.dto

data class LoginResponse(
    val accessToken: String,
    val refreshToken: String,
)

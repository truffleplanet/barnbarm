package com.barnbarm.coreservice.domain.user.dto

data class LoginRequest(
    val email: String,
    val password: String,
)

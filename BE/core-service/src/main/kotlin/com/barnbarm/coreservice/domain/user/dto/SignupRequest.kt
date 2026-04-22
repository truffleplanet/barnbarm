package com.barnbarm.coreservice.domain.user.dto

data class SignupRequest(
    val email: String,
    val nickname: String,
    val password: String,
    val nationalCode: String?,
)

package com.barnbarm.coreservice.domain.user.controller

import com.barnbarm.coreservice.domain.user.dto.LoginRequest
import com.barnbarm.coreservice.domain.user.dto.SignupRequest
import com.barnbarm.coreservice.domain.user.service.UserService
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestHeader
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/api/v1/auth")
class UserController(
    private val userService: UserService,
) {

    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/signup")
    fun signup(@RequestBody request: SignupRequest) = userService.signup(request)

    @PostMapping("/login")
    fun login(@RequestBody request: LoginRequest) = userService.login(request)

    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/logout")
    fun logout(@RequestHeader("Authorization") authorization: String) =
        userService.logout(authorization.removePrefix("Bearer "))

    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/inactive")
    fun inactive(@RequestHeader("Authorization") authorization: String) =
        userService.inactive(authorization.removePrefix("Bearer "))

    @PostMapping("/refresh")
    fun refresh(@RequestHeader("Authorization") authorization: String) =
        userService.refresh(authorization.removePrefix("Bearer "))
}

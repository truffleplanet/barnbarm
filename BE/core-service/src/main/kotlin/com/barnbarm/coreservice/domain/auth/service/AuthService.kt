package com.barnbarm.coreservice.domain.auth.service

import com.barnbarm.coreservice.domain.auth.dto.request.LoginRequest
import com.barnbarm.coreservice.domain.auth.dto.request.SignupRequest
import com.barnbarm.coreservice.domain.auth.dto.response.LoginResponse
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.common.UserRole
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.jwt.JwtProvider
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.beans.factory.annotation.Value
import org.springframework.data.redis.core.StringRedisTemplate
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.util.concurrent.TimeUnit

@Service
class AuthService(
    private val userRepository: UserRepository,
    private val passwordEncoder: BCryptPasswordEncoder,
    private val jwtProvider: JwtProvider,
    private val redisTemplate: StringRedisTemplate,
    @Value("\${image.default-profile-url-prefix}") private val imageUrlPrefix: String,
) {

    @Transactional
    fun signup(request: SignupRequest) {
        if (userRepository.existsByEmail(request.email)) {
            throw BusinessException(ErrorCode.DUPLICATE_EMAIL)
        }

        userRepository.save(
            User(
                email = request.email,
                nickname = request.nickname,
                password = passwordEncoder.encode(request.password),
                nationalCode = request.nationalCode?.let { NationalCode.from(it) },
                role = if (request.email == "admin@gmail.com") UserRole.ADMIN else UserRole.USER,
                profileImageSlots = 1,
                imageUrl = imageUrlPrefix + "profile1.png",
            )
        )
    }

    @Transactional(readOnly = true)
    fun login(request: LoginRequest): LoginResponse {
        val user = userRepository.findByEmail(request.email)
            ?: throw BusinessException(ErrorCode.INVALID_CREDENTIALS)

        if (!user.isActive) {
            throw BusinessException(ErrorCode.DEACTIVATED_ACCOUNT)
        }

        if (!passwordEncoder.matches(request.password, user.password)) {
            throw BusinessException(ErrorCode.INVALID_CREDENTIALS)
        }

        val accessToken = jwtProvider.generateAccessToken(user.id, user.email, user.role.name, user.nationalCode?.name)
        val refreshToken = jwtProvider.generateRefreshToken(user.id, user.email, user.role.name, user.nationalCode?.name)

        redisTemplate.opsForValue().set(
            "refresh:${user.id}",
            refreshToken,
            jwtProvider.getRefreshTokenExpiration(),
            TimeUnit.MILLISECONDS,
        )

        return LoginResponse(accessToken = accessToken, refreshToken = refreshToken)
    }

    fun logout(userId: Long) {
        redisTemplate.delete("refresh:$userId")
    }

    @Transactional
    fun inactive(userId: Long) {
        val user = userRepository.findById(userId).orElseThrow { BusinessException(ErrorCode.INVALID_TOKEN) }
        user.isActive = false
        redisTemplate.delete("refresh:$userId")
    }

    fun refresh(userId: Long, refreshToken: String): LoginResponse {
        val user = userRepository.findById(userId).orElseThrow { BusinessException(ErrorCode.INVALID_TOKEN) }

        val stored = redisTemplate.opsForValue().get("refresh:$userId")
            ?: throw BusinessException(ErrorCode.INVALID_TOKEN)

        if (stored != refreshToken) {
            throw BusinessException(ErrorCode.INVALID_TOKEN)
        }

        val newAccessToken = jwtProvider.generateAccessToken(userId, user.email, user.role.name, user.nationalCode?.name)
        val newRefreshToken = jwtProvider.generateRefreshToken(userId, user.email, user.role.name, user.nationalCode?.name)

        redisTemplate.opsForValue().set(
            "refresh:$userId",
            newRefreshToken,
            jwtProvider.getRefreshTokenExpiration(),
            TimeUnit.MILLISECONDS,
        )

        return LoginResponse(accessToken = newAccessToken, refreshToken = newRefreshToken)
    }
}

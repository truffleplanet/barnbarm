package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.user.dto.SignupRequest
import com.barnbarm.coreservice.domain.user.entity.NationalCode
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.entity.UserRole
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class UserService(
    private val userRepository: UserRepository,
    private val passwordEncoder: BCryptPasswordEncoder,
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
            )
        )
    }
}

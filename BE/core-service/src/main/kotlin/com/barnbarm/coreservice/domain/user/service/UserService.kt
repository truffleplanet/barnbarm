package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.user.dto.request.UserUpdateRequest
import com.barnbarm.coreservice.domain.user.dto.response.UserInfoResponse
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class UserService(
    private val userRepository: UserRepository,
) {

    @Transactional(readOnly = true)
    fun getMyInfo(userId: Long): UserInfoResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.RESOURCE_NOT_FOUND) }
        return UserInfoResponse(
            nickname = user.nickname,
            email = user.email,
            attendanceStreak = user.attendanceStreak,
        )
    }

    @Transactional
    fun updateMyInfo(userId: Long, request: UserUpdateRequest): UserInfoResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.RESOURCE_NOT_FOUND) }
        user.nickname = request.nickname
        return UserInfoResponse(
            nickname = user.nickname,
            email = user.email,
            attendanceStreak = user.attendanceStreak,
        )
    }
}

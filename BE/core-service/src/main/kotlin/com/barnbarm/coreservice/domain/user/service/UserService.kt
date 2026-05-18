package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.user.dto.request.UserUpdateRequest
import com.barnbarm.coreservice.domain.user.dto.response.AttendanceResponse
import com.barnbarm.coreservice.domain.user.dto.response.UserInfoResponse
import com.barnbarm.coreservice.domain.user.entity.AttendanceHistory
import com.barnbarm.coreservice.domain.user.repository.AttendanceRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.beans.factory.annotation.Value
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate

@Service
class UserService(
    private val userRepository: UserRepository,
    private val attendanceRepository: AttendanceRepository,
    @Value("\${image.default-profile-url-prefix}") private val imageUrlPrefix: String,
) {

    @Transactional(readOnly = true)
    fun getMyInfo(userId: Long): UserInfoResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }
        return UserInfoResponse(
            nickname = user.nickname,
            email = user.email,
            attendanceStreak = user.attendanceStreak,
            imageUrl = user.imageUrl,
            placementCompleted = user.placementCompleted,
            nationalCode = user.nationalCode?.name,
        )
    }

    @Transactional
    fun updateMyInfo(userId: Long, request: UserUpdateRequest): UserInfoResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }
        user.nickname = request.nickname
        return UserInfoResponse(
            nickname = user.nickname,
            email = user.email,
            attendanceStreak = user.attendanceStreak,
            imageUrl = user.imageUrl,
            placementCompleted = user.placementCompleted,
            nationalCode = user.nationalCode?.name,
        )
    }

    @Transactional
    fun checkAttendance(userId: Long): AttendanceResponse {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }
        val today = LocalDate.now()
        if (attendanceRepository.existsByUserAndAttendanceDate(user, today)) {
            throw BusinessException(ErrorCode.ALREADY_ATTENDED)
        }
        val attendedYesterday = attendanceRepository.existsByUserAndAttendanceDate(user, today.minusDays(1))

        if (!attendedYesterday) user.resetStreak()
        user.recordAttendance()

        val attendance = attendanceRepository.save(AttendanceHistory(user = user, attendanceDate = today))
        return AttendanceResponse(
            attendanceStreak = user.attendanceStreak,
            attendanceDate = attendance.attendanceDate,
            createdAt = attendance.createdAt,
        )
    }

    @Transactional
    fun chooseImage(userId: Long, imageNum: Long) {

        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

        if (user.profileImageSlots < imageNum) {
            throw BusinessException(ErrorCode.INVALID_IMAGE)
        }

        user.imageUrl = imageUrlPrefix + "profile" + imageNum.toString() + ".png"
        userRepository.save(user)
    }
}

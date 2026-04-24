package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.common.UserRole
import com.barnbarm.coreservice.global.entity.BaseEntity
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import jakarta.persistence.*
import org.springframework.beans.factory.annotation.Value

@Entity
@Table(name = "users")
class User(

    @Column(nullable = false, unique = true)
    val email: String,

    @Column(nullable = false)
    var password: String,

    @Column(nullable = false)
    var nickname: String,

    @Column(name = "image_url")
    var imageUrl: String,

    @Column(name = "profile_image_slots", nullable = false)
    var profileImageSlots: Int = 1,

    @Enumerated(EnumType.STRING)
    @Column(name = "national_code")
    var nationalCode: NationalCode? = null,

    @Column(name = "attendance_streak", nullable = false)
    var attendanceStreak: Int = 0,

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    val role: UserRole = UserRole.USER,

    @Column(name = "is_active", nullable = false)
    var isActive: Boolean = true,

) : BaseEntity() {

    fun recordAttendance() {
        attendanceStreak++
        val earned = when {
            attendanceStreak >= 7 -> 3
            attendanceStreak >= 5 -> 2
            else -> 1
        }
        if (earned > profileImageSlots) profileImageSlots = earned
    }

    fun resetStreak() {
        attendanceStreak = 0
    }
}
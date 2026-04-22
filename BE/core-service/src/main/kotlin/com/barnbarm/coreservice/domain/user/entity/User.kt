package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*

enum class UserRole {
    USER, ADMIN
}

enum class NationalCode {
    JAPAN, CHINA, VIETNAM
}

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
    var imageUrl: String? = null,

    @Enumerated(EnumType.STRING)
    @Column(name = "national_code")
    var nationalCode: NationalCode? = null,

    @Column(name = "attendance_streak", nullable = false)
    var attendanceStreak: Int = 0,

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    val role: UserRole = UserRole.USER,

) : BaseEntity()

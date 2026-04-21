package com.barnbarm.coreservice.domain.user.entity

import com.barnbarm.coreservice.global.entity.BaseEntity
import jakarta.persistence.*
import java.time.LocalDate

@Entity
@Table(name = "attendance_histories")
class AttendanceHistory(

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    val user: User,

    @Column(name = "attendance_date", nullable = false)
    val attendanceDate: LocalDate = LocalDate.now(),

) : BaseEntity()

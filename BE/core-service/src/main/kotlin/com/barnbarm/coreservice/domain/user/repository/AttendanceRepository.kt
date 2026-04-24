package com.barnbarm.coreservice.domain.user.repository

import com.barnbarm.coreservice.domain.user.entity.AttendanceHistory
import com.barnbarm.coreservice.domain.user.entity.User
import org.springframework.data.jpa.repository.JpaRepository
import java.time.LocalDate

interface AttendanceRepository : JpaRepository<AttendanceHistory, Long> {
    fun existsByUserAndAttendanceDate(user: User, attendanceDate: LocalDate): Boolean
}

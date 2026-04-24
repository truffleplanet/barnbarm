package com.barnbarm.coreservice.domain.user.dto.response

import io.swagger.v3.oas.annotations.media.Schema
import java.time.LocalDate
import java.time.LocalDateTime

@Schema(description = "출석 체크 응답")
data class AttendanceResponse(
    @Schema(description = "출석 연속일", example = "11")
    val attendanceStreak: Int,

    @Schema(description = "출석 날짜", example = "2025-07-15")
    val attendanceDate: LocalDate,

    @Schema(description = "생성 시각", example = "2025-07-15T10:06:00")
    val createdAt: LocalDateTime,
)

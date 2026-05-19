package com.barnbarm.coreservice.domain.user.dto.response

import io.swagger.v3.oas.annotations.media.Schema

@Schema(description = "사용자 정보 조회 응답")
data class UserInfoResponse(
    @Schema(description = "닉네임", example = "홍길동")
    val nickname: String,

    @Schema(description = "이메일", example = "hong@example.com")
    val email: String,

    @Schema(description = "출석 연속일", example = "11")
    val attendanceStreak: Int,

    @Schema(description = "이미지 URL", example = "https://example.png")
    val imageUrl: String,

    // P3.15 — FE 가 로그인 직후 redirect 여부 결정에 사용.
    @Schema(description = "맞춤 진단 완료 여부. false 이면 FE 가 onboarding 유도 dialog를 표시한다.")
    val placementCompleted: Boolean,

    @Schema(description = "국적 코드 (예: VIETNAM / JAPAN / CHINA). 미설정 시 null.")
    val nationalCode: String? = null,
)

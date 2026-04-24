package com.barnbarm.coreservice.global.response

import org.springframework.http.HttpStatus

enum class ErrorCode(
    override val httpStatus: Int,
    override val code: String,
    override val message: String,
) : BaseCode {

    // 공통
    INTERNAL_SERVER_ERROR(HttpStatus.INTERNAL_SERVER_ERROR.value(), "INTERNAL_SERVER_ERROR", "서버 내부 오류가 발생했습니다."),
    INVALID_INPUT(HttpStatus.BAD_REQUEST.value(), "INVALID_INPUT", "잘못된 입력값입니다."),
    UNAUTHORIZED(HttpStatus.UNAUTHORIZED.value(), "UNAUTHORIZED", "인증이 필요합니다."),
    FORBIDDEN(HttpStatus.FORBIDDEN.value(), "FORBIDDEN", "접근 권한이 없습니다."),
    RESOURCE_NOT_FOUND(HttpStatus.NOT_FOUND.value(), "RESOURCE_NOT_FOUND", "요청한 리소스를 찾을 수 없습니다."),
    METHOD_NOT_ALLOWED(HttpStatus.METHOD_NOT_ALLOWED.value(), "METHOD_ERROR", "요청 메서드가 올바르지 않습니다."),

    // 유저
    USER_NOT_FOUND(HttpStatus.BAD_REQUEST.value(), "USER_NOT_FOUND", "존재하지 않는 유저입니다."),
    DUPLICATE_EMAIL(HttpStatus.CONFLICT.value(), "DUPLICATE_EMAIL", "이미 사용 중인 이메일입니다."),
    INVALID_CREDENTIALS(HttpStatus.UNAUTHORIZED.value(), "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 올바르지 않습니다."),
    INVALID_TOKEN(HttpStatus.UNAUTHORIZED.value(), "INVALID_TOKEN", "유효하지 않은 토큰입니다."),
    DEACTIVATED_ACCOUNT(HttpStatus.FORBIDDEN.value(), "DEACTIVATED_ACCOUNT", "탈퇴한 계정입니다."),
    INVALID_IMAGE(HttpStatus.BAD_REQUEST.value(), "INVALID_IMAGE", "아직 해당 이미지는 열 수 없습니다."),

    // 출석
    ALREADY_ATTENDED(HttpStatus.CONFLICT.value(), "ALREADY_ATTENDED", "이미 출석 처리된 날입니다."),
}
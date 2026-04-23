package com.barnbarm.coreservice.domain.common

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode

enum class NationalCode(val label: String) {
    JAPAN("일본"),
    CHINA("중국"),
    VIETNAM("베트남");

    companion object {
        fun from(label: String): NationalCode =
            entries.find { it.label == label }
                ?: throw BusinessException(ErrorCode.INVALID_INPUT)
    }
}
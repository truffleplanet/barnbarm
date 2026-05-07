package com.barnbarm.coreservice.domain.common

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode

enum class ConversationCategory(val label: String) {
    SHOPPING("소비"),
    EMERGENCY("긴급"),
    DIRECTIONS("길 찾기"),
    TRANSPORTATION("교통"),
    MEDICAL("의료"),
    ACCOMMODATION("숙박"),
    BANKING("은행/금융"),
    WORK_AND_SCHOOL("직장/학교"),
    LEISURE("여가/취미");

    companion object {
        fun from(label: String): ConversationCategory =
            entries.find { it.label == label }
                ?: throw BusinessException(ErrorCode.INVALID_INPUT)
    }
}

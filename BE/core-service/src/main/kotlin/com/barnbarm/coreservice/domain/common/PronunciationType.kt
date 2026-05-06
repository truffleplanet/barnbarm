package com.barnbarm.coreservice.domain.common

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode

enum class PronunciationType(val label: String) {
    CODA_NEUTRALIZATION("평파열음화"),
    NASALIZATION("비음화"),
    LATERALIZATION("유음화"),
    PALATALIZATION("구개음화"),
    ASPIRATION("거센소리되기(격음화)"),
    TENSIFICATION("된소리되기(경음화)"),
    H_DELETION("ㅎ탈락"),
    CLUSTER_SIMPLIFICATION("자음군단순화"),
    N_INSERTION("ㄴ첨가"),
    RESYLLABIFICATION("연음 법칙");

    companion object {
        fun from(label: String): PronunciationType =
            entries.find { it.label == label }
                ?: throw BusinessException(ErrorCode.INVALID_INPUT)
    }
}
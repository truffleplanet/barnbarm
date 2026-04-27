package com.barnbarm.coreservice.domain.common

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode

enum class PronunciationType(val label: String) {
    // TODO: 승훈님께 여쭤보고 수정하기
    NASALIZATION("비음화"),
    LATERALIZATION("유음화"),
    PALATALIZATION("구개음화"),
    TENSIFICATION("된소리되기"),
    LIQUID_ELISION("ㄹ탈락"),
    H_DELETION("ㅎ탈락"),
    CONSONANT_CLUSTER_SIMPLIFICATION("자음군단순화"),
    N_INSERTION("ㄴ첨가"),
    GLIDE_INSERTION("반모음첨가"),
    ASPIRATION("거센소리되기"),
    VOWEL_CONTRACTION("모음축약"),
    LIAISON("연음 법칙");

    companion object {
        fun from(label: String): PronunciationType =
            entries.find { it.label == label }
                ?: throw BusinessException(ErrorCode.INVALID_INPUT)
    }
}
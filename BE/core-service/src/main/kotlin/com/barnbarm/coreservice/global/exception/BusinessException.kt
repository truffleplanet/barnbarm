package com.barnbarm.coreservice.global.exception

import com.barnbarm.coreservice.global.response.BaseCode

open class BusinessException(val baseCode: BaseCode) : RuntimeException(baseCode.message) {
    companion object {
        fun of(baseCode: BaseCode) = BusinessException(baseCode)
    }
}
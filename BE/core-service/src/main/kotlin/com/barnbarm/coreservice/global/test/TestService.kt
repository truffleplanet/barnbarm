package com.barnbarm.coreservice.global.test

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.stereotype.Service

@Service
class TestService {

    fun getItem(id: Long): Map<String, Any> {
        if (id <= 0) throw BusinessException(ErrorCode.INVALID_INPUT)
        return mapOf("id" to id, "name" to "테스트 아이템 $id")
    }

    fun createItem(name: String): Map<String, Any> {
        if (name.isBlank()) throw BusinessException(ErrorCode.INVALID_INPUT)
        return mapOf("id" to 1L, "name" to name)
    }

    fun deleteItem(id: Long) {
        if (id <= 0) throw BusinessException(ErrorCode.RESOURCE_NOT_FOUND)
    }
}

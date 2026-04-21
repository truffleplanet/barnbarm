package com.barnbarm.coreservice.global.test

import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ApiResponse
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/test")
class TestController {

    @GetMapping("/success")
    fun success() = mapOf("id" to 1, "name" to "테스트")

    @GetMapping("/success-no-content")
    fun successNoContent() = ApiResponse.success()

    @GetMapping("/success-custom")
    fun successCustom() = ApiResponse.success(201, "생성되었습니다.", mapOf("id" to 42))

    @GetMapping("/fail-code")
    fun failWithCode(): Any = throw BusinessException(ErrorCode.RESOURCE_NOT_FOUND)

    @GetMapping("/fail-custom")
    fun failCustom(): Any = throw BusinessException(ErrorCode.INVALID_INPUT)
}

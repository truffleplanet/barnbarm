package com.barnbarm.coreservice.global.response

import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test

class ApiResponseTest {

    @Test
    fun `success with data`() {
        val response = ApiResponse.success("hello")

        assertTrue(response.isSuccess)
        assertEquals(200, response.code)
        assertEquals("요청에 성공하였습니다.", response.message)
        assertEquals("hello", response.result)
    }

    @Test
    fun `success without data`() {
        val response = ApiResponse.success()

        assertEquals(204, response.statusCode.value())
        assertNull(response.body)
    }

    @Test
    fun `success with custom code and message`() {
        val response = ApiResponse.success(201, "생성되었습니다.", mapOf("id" to 1L))

        assertTrue(response.isSuccess)
        assertEquals(201, response.code)
        assertEquals("생성되었습니다.", response.message)
        assertEquals(mapOf("id" to 1L), response.result)
    }

    @Test
    fun `fail with BaseCode`() {
        val response = ApiResponse.fail(ErrorCode.RESOURCE_NOT_FOUND)

        assertFalse(response.isSuccess)
        assertEquals(404, response.code)
        assertEquals(ErrorCode.RESOURCE_NOT_FOUND.message, response.message)
        assertNull(response.result)
    }

    @Test
    fun `fail with custom code and message`() {
        val response = ApiResponse.fail(400, "잘못된 요청입니다.")

        assertFalse(response.isSuccess)
        assertEquals(400, response.code)
        assertEquals("잘못된 요청입니다.", response.message)
        assertNull(response.result)
    }
}

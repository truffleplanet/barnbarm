package com.barnbarm.coreservice.global.response

interface BaseCode {
    val httpStatus: Int
    val code: String
    val message: String
}
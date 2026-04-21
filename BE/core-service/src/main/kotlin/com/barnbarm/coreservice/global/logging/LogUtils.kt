package com.barnbarm.coreservice.global.logging

import jakarta.servlet.http.HttpServletRequest
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Component

@Component
class LogUtils {

    private val log = LoggerFactory.getLogger(LogUtils::class.java)

    fun exception(e: Throwable?): String = e?.message ?: ""

    fun debug(msg: String?, vararg args: Any?) {
        if (log.isDebugEnabled) log.debug(">>> [DEBUG] $msg", *args)
    }

    fun info(msg: String?, vararg args: Any?) {
        if (log.isInfoEnabled) log.info(">>> [INFO] $msg", *args)
    }

    fun warn(msg: String?, vararg args: Any?) {
        if (log.isWarnEnabled) log.warn(">>> [WARN] $msg", *args)
    }

    fun error(msg: String?, vararg args: Any?) {
        if (log.isErrorEnabled) log.error(">>> [ERROR] $msg", *args)
    }

    fun error(e: Throwable?, request: HttpServletRequest?) {
        if (request == null) {
            log.error(">>> Exception : {}", exception(e), e)
            return
        }
        log.error(">>> Request URI : [{}] {}", request.method, request.requestURI)
        log.error(">>> Exception : {}", exception(e), e)
    }
}
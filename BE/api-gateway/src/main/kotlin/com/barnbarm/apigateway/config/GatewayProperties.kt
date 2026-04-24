package com.barnbarm.apigateway.config

import org.springframework.boot.context.properties.ConfigurationProperties
import org.springframework.context.annotation.Configuration

@Configuration
@ConfigurationProperties(prefix = "gateway")
class GatewayProperties {
    var whitelistPaths: List<String> = emptyList()
    var cors: CorsProperties = CorsProperties()

    class CorsProperties {
        var allowedOrigins: List<String> = emptyList()
        var allowedMethods: List<String> = listOf("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
        var allowedHeaders: List<String> = listOf("*")
        var exposedHeaders: List<String> = emptyList()
        var allowCredentials: Boolean = true
        var maxAge: Long = 3600
    }
}

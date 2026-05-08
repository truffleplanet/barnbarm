package com.barnbarm.apigateway.config

import org.springframework.beans.factory.annotation.Value
import org.springframework.context.annotation.Configuration

@Configuration
class ServiceProperties(

    @Value("\${service.core-url}") val authUrl: String,
    @Value("\${service.core-url}") val userUrl: String,
    @Value("\${service.ai-url}") val speechUrl: String,
    @Value("\${service.ai-url}") val pronunciationUrl: String,
    @Value("\${service.core-url}") val conversationUrl: String,
    @Value("\${service.core-url}") val coreUrl: String,
    @Value("\${service.ai-url}") val aiUrl: String,
)

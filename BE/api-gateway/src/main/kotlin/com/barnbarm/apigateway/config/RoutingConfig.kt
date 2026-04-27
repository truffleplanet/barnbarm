package com.barnbarm.apigateway.config

import org.springframework.cloud.gateway.server.mvc.filter.BeforeFilterFunctions
import org.springframework.cloud.gateway.server.mvc.handler.GatewayRouterFunctions
import org.springframework.cloud.gateway.server.mvc.handler.HandlerFunctions
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.web.servlet.function.RequestPredicates
import org.springframework.web.servlet.function.RouterFunction
import org.springframework.web.servlet.function.ServerResponse

@Configuration
class RoutingConfig(private val service: ServiceProperties) {

    @Bean
    fun authRoutes(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("auth-service")
            .route(RequestPredicates.path("/api/v1/auth"), HandlerFunctions.http(service.authUrl))
            .route(RequestPredicates.path("/api/v1/auth/**"), HandlerFunctions.http(service.authUrl))
            .build()

    @Bean
    fun userRoutes(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("user-service")
            .route(RequestPredicates.path("/api/v1/users/**"), HandlerFunctions.http(service.userUrl))
            .build()

    @Bean
    fun speechRoutes(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("speech-service")
            .route(RequestPredicates.path("/api/v1/speech/**"), HandlerFunctions.http(service.speechUrl))
            .build()

    @Bean
    fun practiceRoutes(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("pronunciation-service")
            .route(RequestPredicates.path("/api/v1/pronunciations/**"), HandlerFunctions.http(service.practiceUrl))
            .build()

    @Bean
    fun conversationRoutes(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("conversation-service")
            .route(RequestPredicates.path("/api/v1/conversations/**"), HandlerFunctions.http(service.conversationUrl))
            .build()

    @Bean
    fun coreServiceApiDocs(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("core-service-api-docs")
            .route(RequestPredicates.path("/v3/api-docs/core-service"), HandlerFunctions.http(service.coreUrl))
            .before(BeforeFilterFunctions.rewritePath("/v3/api-docs/core-service", "/v3/api-docs"))
            .build()

    @Bean
    fun aiServiceApiDocs(): RouterFunction<ServerResponse> =
        GatewayRouterFunctions.route("ai-service-api-docs")
            .route(RequestPredicates.path("/v3/api-docs/ai-service"), HandlerFunctions.http(service.aiUrl))
            .before(BeforeFilterFunctions.rewritePath("/v3/api-docs/ai-service", "/openapi.json"))
            .build()
}

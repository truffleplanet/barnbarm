package com.barnbarm.apigateway.config

import com.barnbarm.apigateway.filter.ATTR_USER_EMAIL
import com.barnbarm.apigateway.filter.ATTR_USER_ID
import com.barnbarm.apigateway.filter.ATTR_USER_ROLE
import java.net.URI
import java.util.function.Function
import org.springframework.cloud.gateway.server.mvc.filter.BeforeFilterFunctions
import org.springframework.cloud.gateway.server.mvc.handler.GatewayRouterFunctions
import org.springframework.cloud.gateway.server.mvc.handler.HandlerFunctions
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.core.annotation.Order
import org.springframework.http.HttpMethod
import org.springframework.web.servlet.function.RequestPredicates
import org.springframework.web.servlet.function.RouterFunction
import org.springframework.web.servlet.function.ServerRequest
import org.springframework.web.servlet.function.ServerResponse

@Configuration
class RoutingConfig(private val service: ServiceProperties) {

    private fun injectUserHeaders() =
            Function<ServerRequest, ServerRequest> { req ->
                val userId = req.servletRequest().getAttribute(ATTR_USER_ID) as? String
                if (userId != null) {
                    ServerRequest.from(req)
                            .header(ATTR_USER_ID, userId)
                            .header(
                                    ATTR_USER_ROLE,
                                    req.servletRequest().getAttribute(ATTR_USER_ROLE) as? String
                                            ?: ""
                            )
                            .header(
                                    ATTR_USER_EMAIL,
                                    req.servletRequest().getAttribute(ATTR_USER_EMAIL) as? String
                                            ?: ""
                            )
                            .build()
                } else {
                    req
                }
            }

    @Bean
    fun authRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("auth-service")
                    .route(
                            RequestPredicates.path("/api/v1/auth"),
                            HandlerFunctions.http(URI.create(service.authUrl))
                    )
                    .route(
                            RequestPredicates.path("/api/v1/auth/**"),
                            HandlerFunctions.http(URI.create(service.authUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    fun userRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("user-service")
                    .route(
                            RequestPredicates.path("/api/v1/users/**"),
                            HandlerFunctions.http(URI.create(service.userUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    @Order(1)
    fun speechBookmarkRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("speech-bookmark-service")
                    .route(
                            RequestPredicates.method(HttpMethod.POST)
                                    .and(RequestPredicates.path("/api/v1/speech/bookmarks")),
                            HandlerFunctions.http(URI.create(service.coreUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    fun speechRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("speech-service")
                    .route(
                            RequestPredicates.path("/api/v1/speech"),
                            HandlerFunctions.http(URI.create(service.speechUrl))
                    )
                    .route(
                            RequestPredicates.path("/api/v1/speech/**"),
                            HandlerFunctions.http(URI.create(service.speechUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    fun practiceRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("pronunciation-service")
                    .route(
                            RequestPredicates.path("/api/v1/pronunciations"),
                            HandlerFunctions.http(URI.create(service.practiceUrl))
                    )
                    .route(
                            RequestPredicates.path("/api/v1/pronunciations/**"),
                            HandlerFunctions.http(URI.create(service.practiceUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    fun conversationRoutes(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("conversation-service")
                    .route(
                            RequestPredicates.path("/api/v1/conversations"),
                            HandlerFunctions.http(URI.create(service.conversationUrl))
                    )
                    .route(
                            RequestPredicates.path("/api/v1/conversations/**"),
                            HandlerFunctions.http(URI.create(service.conversationUrl))
                    )
                    .before(injectUserHeaders())
                    .build()

    @Bean
    fun coreServiceApiDocs(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("core-service-api-docs")
                    .route(
                            RequestPredicates.path("/v3/api-docs/core-service"),
                            HandlerFunctions.http(URI.create(service.coreUrl))
                    )
                    .before(
                            BeforeFilterFunctions.rewritePath(
                                    "/v3/api-docs/core-service",
                                    "/v3/api-docs"
                            )
                    )
                    .build()

    @Bean
    fun aiServiceApiDocs(): RouterFunction<ServerResponse> =
            GatewayRouterFunctions.route("ai-service-api-docs")
                    .route(
                            RequestPredicates.path("/v3/api-docs/ai-service"),
                            HandlerFunctions.http(URI.create(service.aiUrl))
                    )
                    .before(
                            BeforeFilterFunctions.rewritePath(
                                    "/v3/api-docs/ai-service",
                                    "/openapi.json"
                            )
                    )
                    .build()
}

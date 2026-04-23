package com.barnbarm.coreservice.global.config

import io.swagger.v3.oas.models.Components
import io.swagger.v3.oas.models.OpenAPI
import io.swagger.v3.oas.models.security.SecurityRequirement
import io.swagger.v3.oas.models.security.SecurityScheme
import io.swagger.v3.oas.models.servers.Server
import org.springdoc.core.customizers.GlobalOpenApiCustomizer
import org.springdoc.core.customizers.ServerBaseUrlCustomizer
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration

@Configuration
class SwaggerConfig {

    @Bean
    fun coreServiceOpenAPI(): OpenAPI = OpenAPI()
        .addSecurityItem(SecurityRequirement().addList(BEARER_AUTH))
        .components(
            Components().addSecuritySchemes(
                BEARER_AUTH,
                SecurityScheme()
                    .name("Authorization")
                    .type(SecurityScheme.Type.HTTP)
                    .scheme("bearer")
                    .bearerFormat("JWT")
            )
        )
        .servers(
            listOf(
                Server().url("/")
            )
        )

    @Bean
    fun forceGatewayServerCustomizer(): ServerBaseUrlCustomizer =
        ServerBaseUrlCustomizer { _, _ -> "/" }

    @Bean
    fun forceRelativeServerOpenApiCustomizer(): GlobalOpenApiCustomizer =
        GlobalOpenApiCustomizer { openApi ->
            openApi.servers = listOf(Server().url("/"))
        }

    companion object {
        private const val BEARER_AUTH = "BearerAuth"
    }
}

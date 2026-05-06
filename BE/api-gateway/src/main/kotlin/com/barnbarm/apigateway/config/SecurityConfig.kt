package com.barnbarm.apigateway.config

import com.barnbarm.apigateway.filter.JwtAuthenticationFilter
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.http.HttpMethod
import org.springframework.security.config.annotation.web.builders.HttpSecurity
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity
import org.springframework.security.config.http.SessionCreationPolicy
import org.springframework.security.web.SecurityFilterChain
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter
import org.springframework.web.cors.CorsConfiguration
import org.springframework.web.cors.CorsConfigurationSource
import org.springframework.web.cors.UrlBasedCorsConfigurationSource

@Configuration
@EnableWebSecurity
class SecurityConfig(
        private val jwtAuthenticationFilter: JwtAuthenticationFilter,
        private val gatewayProperties: GatewayProperties,
        private val entryPoint: JwtAuthenticationEntryPoint,
) {

    @Bean
    fun securityFilterChain(http: HttpSecurity): SecurityFilterChain {
        http
                .csrf { it.disable() }
                .cors { it.configurationSource(corsConfigurationSource()) }
                .httpBasic { it.disable() }
                .formLogin { it.disable() }
                .sessionManagement { it.sessionCreationPolicy(SessionCreationPolicy.STATELESS) }
                .authorizeHttpRequests { auth ->
                    auth.requestMatchers(HttpMethod.OPTIONS, "/**").permitAll()
                    auth.requestMatchers(*SWAGGER_PATHS).permitAll()
                    auth.requestMatchers(*PUBLIC_PATHS).permitAll()
                    gatewayProperties.whitelistPaths.forEach { path ->
                        auth.requestMatchers(path).permitAll()
                    }
                    auth.anyRequest().authenticated()
                }
                .exceptionHandling { it.authenticationEntryPoint(entryPoint) }
                .addFilterBefore(
                        jwtAuthenticationFilter,
                        UsernamePasswordAuthenticationFilter::class.java
                )

        return http.build()
    }

    @Bean
    fun corsConfigurationSource(): CorsConfigurationSource {
        val configuration = CorsConfiguration()

        configuration.allowedOrigins =
                listOf(
                        "http://localhost:8080",
                        "http://localhost:3000",
                        "https://barnbarm.kr",
                        "https://www.barnbarm.kr",
                        "https://api.barnbarm.kr"
                )

        configuration.allowedMethods = listOf("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
        configuration.allowedHeaders = listOf("*")
        configuration.allowCredentials = true
        configuration.maxAge = 3600

        val source = UrlBasedCorsConfigurationSource()
        source.registerCorsConfiguration("/**", configuration)
        return source
    }

    companion object {
        private val SWAGGER_PATHS =
                arrayOf(
                        "/swagger-ui/**",
                        "/swagger-ui.html",
                        "/v3/api-docs/**",
                        "/v3/api-docs.yaml",
                        "/webjars/**",
                )

        private val PUBLIC_PATHS =
                arrayOf(
                        "/api/v1/auth/signup",
                        "/api/v1/auth/login",
                        "/actuator/health",
                        "/actuator/prometheus",
                )
    }
}

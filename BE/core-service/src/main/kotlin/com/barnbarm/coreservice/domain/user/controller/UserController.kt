package com.barnbarm.coreservice.domain.user.controller

import com.barnbarm.coreservice.domain.user.dto.request.UserUpdateRequest
import com.barnbarm.coreservice.domain.user.dto.response.AttendanceResponse
import com.barnbarm.coreservice.domain.user.dto.response.UserInfoResponse
import com.barnbarm.coreservice.domain.user.service.UserService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.ExampleObject
import io.swagger.v3.oas.annotations.media.Schema
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.http.HttpStatus
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PatchMapping
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@Tag(name = "User", description = "사용자 API")
@RestController
@RequestMapping("/api/v1/users")
class UserController(
    private val userService: UserService,
) {

    @Operation(summary = "내 정보 조회")
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "조회 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = UserInfoResponse::class))]
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"RESOURCE_NOT_FOUND","message":"요청한 리소스를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @GetMapping
    fun getMyInfo(authentication: Authentication) =
        userService.getMyInfo(authentication.currentUserId())

    @Operation(summary = "내 정보 수정")
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "수정 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = UserInfoResponse::class))]
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"RESOURCE_NOT_FOUND","message":"요청한 리소스를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @PatchMapping
    fun updateMyInfo(
        authentication: Authentication,
        @RequestBody request: UserUpdateRequest,
    ) = userService.updateMyInfo(authentication.currentUserId(), request)

    @Operation(summary = "출석 체크")
    @ApiResponses(
        ApiResponse(
            responseCode = "200", description = "출석 성공",
            content = [Content(mediaType = "application/json", schema = Schema(implementation = AttendanceResponse::class))]
        ),
        ApiResponse(
            responseCode = "409", description = "이미 출석 처리됨",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"ALREADY_ATTENDED","message":"이미 출석 처리된 날입니다."}""")]
            )]
        ),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"RESOURCE_NOT_FOUND","message":"요청한 리소스를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @PostMapping("/attendances")
    fun checkAttendance(authentication: Authentication) =
        userService.checkAttendance(authentication.currentUserId())

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()

    @Operation(summary = "프로필 사진 선택")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PatchMapping("/images")
    fun chooseImage(
        authentication: Authentication,
        @RequestParam imageNum: Long,
    ) = userService.chooseImage(authentication.currentUserId(), imageNum)

}

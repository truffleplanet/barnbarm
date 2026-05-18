package com.barnbarm.coreservice.domain.speech.controller

import com.barnbarm.coreservice.domain.speech.dto.request.RetryAttemptRequest
import com.barnbarm.coreservice.domain.speech.dto.request.SaveBookmarkRequest
import com.barnbarm.coreservice.domain.speech.dto.response.BookmarkResponse
import com.barnbarm.coreservice.domain.speech.service.SpeechService
import io.swagger.v3.oas.annotations.Operation
import io.swagger.v3.oas.annotations.media.Content
import io.swagger.v3.oas.annotations.media.ExampleObject
import io.swagger.v3.oas.annotations.responses.ApiResponse
import io.swagger.v3.oas.annotations.responses.ApiResponses
import io.swagger.v3.oas.annotations.tags.Tag
import org.springframework.http.HttpStatus
import org.springframework.security.core.Authentication
import org.springframework.web.bind.annotation.DeleteMapping
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PatchMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@Tag(name = "Speech", description = "발음 연습 저장 API")
@RestController
@RequestMapping("/api/v1/speech")
class SpeechController(
    private val speechService: SpeechService,
) {

    @Operation(summary = "취약 발음 북마크 목록 조회")
    @ApiResponses(
        ApiResponse(responseCode = "200", description = "조회 성공"),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"USER_NOT_FOUND","message":"사용자를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @GetMapping("/bookmarks")
    fun getBookmarks(authentication: Authentication): List<BookmarkResponse> =
        speechService.getBookmarks(authentication.currentUserId())

    @Operation(summary = "발음 연습 북마크 저장")
    @ApiResponses(
        ApiResponse(responseCode = "204", description = "저장 성공"),
        ApiResponse(
            responseCode = "404", description = "사용자를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"USER_NOT_FOUND","message":"사용자를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PostMapping("/bookmarks")
    fun saveBookmark(
        authentication: Authentication,
        @RequestBody request: SaveBookmarkRequest,
    ) = speechService.saveBookmark(authentication.currentUserId(), request)

    @Operation(summary = "북마크 다시 풀기 시도 기록")
    @ApiResponses(
        ApiResponse(responseCode = "200", description = "갱신 성공"),
        ApiResponse(
            responseCode = "403", description = "다른 사용자의 북마크",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"FORBIDDEN","message":"접근 권한이 없습니다."}""")]
            )]
        ),
        ApiResponse(
            responseCode = "404", description = "북마크를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"RESOURCE_NOT_FOUND","message":"요청한 리소스를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @PatchMapping("/bookmarks/{id}/attempt")
    fun recordRetryAttempt(
        authentication: Authentication,
        @PathVariable id: Long,
        @RequestBody request: RetryAttemptRequest,
    ): BookmarkResponse =
        speechService.recordRetryAttempt(authentication.currentUserId(), id, request)

    @Operation(summary = "취약 발음 북마크 삭제")
    @ApiResponses(
        ApiResponse(responseCode = "204", description = "삭제 성공"),
        ApiResponse(
            responseCode = "403", description = "다른 사용자의 북마크",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"FORBIDDEN","message":"접근 권한이 없습니다."}""")]
            )]
        ),
        ApiResponse(
            responseCode = "404", description = "북마크를 찾을 수 없음",
            content = [Content(
                mediaType = "application/json",
                examples = [ExampleObject(value = """{"isSuccess":false,"code":"RESOURCE_NOT_FOUND","message":"요청한 리소스를 찾을 수 없습니다."}""")]
            )]
        ),
    )
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @DeleteMapping("/bookmarks/{id}")
    fun deleteBookmark(
        authentication: Authentication,
        @PathVariable id: Long,
    ) = speechService.deleteBookmark(authentication.currentUserId(), id)

    private fun Authentication.currentUserId(): Long = principal.toString().toLong()
}

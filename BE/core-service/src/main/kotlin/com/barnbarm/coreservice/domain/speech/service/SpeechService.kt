package com.barnbarm.coreservice.domain.speech.service

import com.barnbarm.coreservice.domain.speech.dto.request.SaveBookmarkRequest
import com.barnbarm.coreservice.domain.speech.dto.response.BookmarkResponse
import com.barnbarm.coreservice.domain.user.entity.UserPractice
import com.barnbarm.coreservice.domain.user.entity.UserPracticeFeedback
import com.barnbarm.coreservice.domain.user.repository.UserPracticeRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class SpeechService(
    private val userRepository: UserRepository,
    private val userPracticeRepository: UserPracticeRepository,
) {

    @Transactional
    fun saveBookmark(userId: Long, request: SaveBookmarkRequest) {
        val user = userRepository.findById(userId)
            .orElseThrow { BusinessException(ErrorCode.USER_NOT_FOUND) }

        val practice = UserPractice(
            user = user,
            originalText = request.original,
            standardPronunciation = request.standardPronunciation,
            userPronunciation = request.userPronunciation,
        )

        request.feedback.forEach { item ->
            practice.feedbacks.add(
                UserPracticeFeedback(
                    practice = practice,
                    pronunciationType = item.type,
                    content = item.content,
                )
            )
        }

        userPracticeRepository.save(practice)
    }

    @Transactional(readOnly = true)
    fun getBookmarks(userId: Long): List<BookmarkResponse> =
        userPracticeRepository.findAllByUserId(userId).map { BookmarkResponse.from(it) }

    @Transactional
    fun deleteBookmark(userId: Long, bookmarkId: Long) {
        val practice = userPracticeRepository.findById(bookmarkId)
            .orElseThrow { BusinessException(ErrorCode.RESOURCE_NOT_FOUND) }
        if (practice.user.id != userId) throw BusinessException(ErrorCode.FORBIDDEN)
        userPracticeRepository.delete(practice)
    }
}

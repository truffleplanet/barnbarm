package com.barnbarm.coreservice.domain.speech.service

import com.barnbarm.coreservice.domain.common.PronunciationType
import com.barnbarm.coreservice.domain.speech.dto.request.SaveBookmarkRequest
import com.barnbarm.coreservice.domain.user.entity.UserPractice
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

        userPracticeRepository.save(
            UserPractice(
                user = user,
                pronunciationType = PronunciationType.from(request.type),
                originalText = request.original,
                standardPronunciation = request.standardPronunciation,
                userPronunciation = request.userPronunciation,
                content = request.content,
            )
        )
    }
}

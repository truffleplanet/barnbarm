package com.barnbarm.coreservice.domain.user.repository

import com.barnbarm.coreservice.domain.user.entity.UserPractice
import org.springframework.data.jpa.repository.EntityGraph
import org.springframework.data.jpa.repository.JpaRepository

interface UserPracticeRepository : JpaRepository<UserPractice, Long> {

    @EntityGraph(attributePaths = ["feedbacks"])
    fun findAllByUserId(userId: Long): List<UserPractice>
}

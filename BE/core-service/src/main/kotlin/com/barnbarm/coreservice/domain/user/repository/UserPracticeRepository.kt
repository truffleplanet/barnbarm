package com.barnbarm.coreservice.domain.user.repository

import com.barnbarm.coreservice.domain.user.entity.UserPractice
import org.springframework.data.jpa.repository.JpaRepository

interface UserPracticeRepository : JpaRepository<UserPractice, Long>

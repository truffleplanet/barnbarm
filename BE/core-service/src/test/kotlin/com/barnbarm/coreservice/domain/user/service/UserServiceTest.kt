package com.barnbarm.coreservice.domain.user.service

import com.barnbarm.coreservice.domain.common.Difficulty
import com.barnbarm.coreservice.domain.common.NationalCode
import com.barnbarm.coreservice.domain.user.entity.AttendanceHistory
import com.barnbarm.coreservice.domain.user.entity.User
import com.barnbarm.coreservice.domain.user.repository.AttendanceRepository
import com.barnbarm.coreservice.domain.user.repository.UserRepository
import com.barnbarm.coreservice.global.exception.BusinessException
import com.barnbarm.coreservice.global.response.ErrorCode
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.extension.ExtendWith
import org.mockito.ArgumentMatchers.any
import org.mockito.Mock
import org.mockito.Mockito.`when`
import org.mockito.Mockito.verify
import org.mockito.junit.jupiter.MockitoExtension
import java.time.LocalDate
import java.util.Optional

@ExtendWith(MockitoExtension::class)
class UserServiceTest {

    @Mock private lateinit var userRepository: UserRepository
    @Mock private lateinit var attendanceRepository: AttendanceRepository

    private lateinit var userService: UserService
    private val imageUrlPrefix = "https://test-bucket.s3.amazonaws.com/images/default/"

    @BeforeEach
    fun setUp() {
        userService = UserService(userRepository, attendanceRepository, imageUrlPrefix)
    }

    private fun createUser(
        profileImageSlots: Int = 1,
        attendanceStreak: Int = 0,
    ) = User(
        email = "test@test.com",
        password = "password",
        nickname = "tester",
        imageUrl = "default.png",
        profileImageSlots = profileImageSlots,
        attendanceStreak = attendanceStreak,
    )

    @Nested
    @DisplayName("checkAttendance 테스트")
    inner class CheckAttendanceTest {
        @Test
        fun `checkAttendance - 존재하지 않는 유저면 USER_NOT_FOUND 예외가 발생한다`() {
            `when`(userRepository.findById(1L)).thenReturn(Optional.empty())

            val exception = assertThrows<BusinessException> {
                userService.checkAttendance(1L)
            }
            assertEquals(ErrorCode.USER_NOT_FOUND, exception.baseCode)
        }

        @Test
        fun `checkAttendance - 오늘 이미 출석했으면 ALREADY_ATTENDED 예외가 발생한다`() {
            val user = createUser()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(attendanceRepository.existsByUserAndAttendanceDate(user, LocalDate.now())).thenReturn(true)

            val exception = assertThrows<BusinessException> {
                userService.checkAttendance(1L)
            }
            assertEquals(ErrorCode.ALREADY_ATTENDED, exception.baseCode)
        }

        @Test
        fun `checkAttendance - 어제 출석했으면 streak가 연속 증가한다`() {
            val user = createUser(attendanceStreak = 3)
            val today = LocalDate.now()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(attendanceRepository.existsByUserAndAttendanceDate(user, today)).thenReturn(false)
            `when`(attendanceRepository.existsByUserAndAttendanceDate(user, today.minusDays(1))).thenReturn(true)
            `when`(attendanceRepository.save(any(AttendanceHistory::class.java))).thenReturn(AttendanceHistory(user, today))

            val result = userService.checkAttendance(1L)

            assertEquals(4, result.attendanceStreak)
        }

        @Test
        fun `checkAttendance - 어제 출석하지 않았으면 streak가 1로 초기화된다`() {
            val user = createUser(attendanceStreak = 5)
            val today = LocalDate.now()
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))
            `when`(attendanceRepository.existsByUserAndAttendanceDate(user, today)).thenReturn(false)
            `when`(attendanceRepository.existsByUserAndAttendanceDate(user, today.minusDays(1))).thenReturn(false)
            `when`(attendanceRepository.save(any(AttendanceHistory::class.java))).thenReturn(AttendanceHistory(user, today))

            val result = userService.checkAttendance(1L)

            assertEquals(1, result.attendanceStreak)
        }
    }


    @Nested
    @DisplayName("getMyInfo — placementCompleted + nationalCode 노출")
    inner class GetMyInfoPlacementTest {

        @Test
        fun `진단 미완료 사용자는 placementCompleted=false를 반환한다`() {
            val user = createUser()  // placementCompleted 기본값 = false
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val result = userService.getMyInfo(1L)

            assertFalse(result.placementCompleted)
            assertNull(result.nationalCode)
        }

        @Test
        fun `진단 완료 사용자는 placementCompleted=true를 반환한다`() {
            val user = createUser()
            user.applyPlacement(Difficulty.INTERMEDIATE, listOf("VI_CODA_LIQUID_LOSS"))
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val result = userService.getMyInfo(1L)

            assertTrue(result.placementCompleted)
        }

        @Test
        fun `국적 코드가 있으면 nationalCode 이름이 응답에 포함된다`() {
            val user = User(
                email = "test@test.com",
                password = "pw",
                nickname = "tester",
                imageUrl = "img.png",
                nationalCode = NationalCode.VIETNAM,
            )
            `when`(userRepository.findById(2L)).thenReturn(Optional.of(user))

            val result = userService.getMyInfo(2L)

            assertEquals("VIETNAM", result.nationalCode)
        }
    }

    @Nested
    @DisplayName("chooseImage 테스트")
    inner class ChooseImageTest {
        @Test
        fun `chooseImage - 존재하지 않는 유저면 USER_NOT_FOUND 예외가 발생한다`() {
            `when`(userRepository.findById(1L)).thenReturn(Optional.empty())

            val exception = assertThrows<BusinessException> {
                userService.chooseImage(1L, 1L)
            }
            assertEquals(ErrorCode.USER_NOT_FOUND, exception.baseCode)
        }

        @Test
        fun `chooseImage - 보유한 slot을 초과한 이미지를 선택하면 INVALID_IMAGE 예외가 발생한다`() {
            val user = createUser(profileImageSlots = 1)
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            val exception = assertThrows<BusinessException> {
                userService.chooseImage(1L, 3L)
            }
            assertEquals(ErrorCode.INVALID_IMAGE, exception.baseCode)
        }

        @Test
        fun `chooseImage - 정상 선택 시 imageUrl이 slot 번호에 맞게 변경된다`() {
            val user = createUser(profileImageSlots = 3)
            `when`(userRepository.findById(1L)).thenReturn(Optional.of(user))

            userService.chooseImage(1L, 2L)

            assertEquals("${imageUrlPrefix}profile2.png", user.imageUrl)
            verify(userRepository).save(user)
        }
    }
}
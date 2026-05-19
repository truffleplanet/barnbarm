package com.barnbarm.coreservice.domain.common

/**
 * 회화 시나리오 난이도. ConversationDataset.difficulty 에 저장된다.
 *
 * null = 난이도 미지정 (일반 풀에 포함).
 * BEGINNER   — 짧은 문장, 빈도어 중심, 복잡한 음운 변동 없음
 * INTERMEDIATE — 중간 길이, 생활 어휘, 일부 음운 변동 포함
 * ADVANCED   — 장문, 전문 어휘, 종성·격음·경음 복합 사용
 */
enum class Difficulty {
    BEGINNER,
    INTERMEDIATE,
    ADVANCED,
}

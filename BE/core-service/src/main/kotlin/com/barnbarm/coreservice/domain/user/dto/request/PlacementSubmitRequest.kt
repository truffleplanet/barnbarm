package com.barnbarm.coreservice.domain.user.dto.request

import io.swagger.v3.oas.annotations.media.Schema

/**
 * P3.15 — placement test 결과 제출 요청 본문.
 *
 * FE 가 사용자에게 5~7 문장을 읽힌 뒤 각 문장의 분석 결과를 그대로 전달한다.
 * 분석 결과 자체는 발음 분석 파이프라인(POST /speech/records → polling) 의 응답
 * 구조를 재사용하므로 BE 가 별도로 음성 처리를 다시 하지 않는다.
 *
 * 입력 검증:
 *   - attempts 최소 3개 이상 — 너무 적으면 신뢰도 낮아 INVALID_INPUT.
 *   - attempts 최대 10개 — 비정상 페이로드 가드.
 *   - sentenceId 중복 금지 — 동일 문장을 두 번 보내는 경우 거부.
 */
@Schema(description = "P3.15 placement test 결과 제출")
data class PlacementSubmitRequest(
    @Schema(description = "5~7 문장의 발음 분석 결과 리스트", required = true)
    val attempts: List<PlacementAttempt>,
)

/**
 * 한 문장 단위 분석 결과.
 *
 * ``sentenceId`` 는 FE 의 ``features/placement/data/sentences.ts`` 에 정의된 정적 id.
 * BE 는 이를 검증 식별자로만 사용한다(중복 detection). 정확한 의미 매핑이 필요한 미래
 * 사용처가 등장하면 enum 으로 승격할 수 있다.
 *
 * ``wordResults`` 는 발음 분석 파이프라인 응답(WS0 contract) 의 ``wordResults`` 와 동형.
 * 단어별 phoneme 진단 + isCorrect 가 들어있다.
 */
@Schema(description = "placement 한 문장 분석 결과")
data class PlacementAttempt(
    @Schema(description = "FE 가 부여한 placement 문장 id (중복 식별용)", example = "p-beg-01")
    val sentenceId: String,

    @Schema(description = "학습자가 읽은 표준 문장 텍스트", example = "안녕하세요.")
    val sentenceText: String,

    @Schema(description = "단어별 진단 결과 리스트 (WS0 wordResults 와 동형)")
    val wordResults: List<PlacementWordResult>,
)

/**
 * 단어 단위 진단 — 발음 분석 파이프라인의 ``PronunciationResultItem`` 부분 채택.
 *
 * BE 가 사용하는 필드만 받는다(서비스 로직이 필요한 ``isCorrect`` + ``phonemeResults``).
 * 그 외 필드(피드백, recognizedText 등) 는 placement 산출에 불필요하므로 무시.
 */
@Schema(description = "placement 한 단어 분석 결과")
data class PlacementWordResult(
    @Schema(description = "단어 정답 여부", example = "true")
    val isCorrect: Boolean,

    @Schema(description = "phoneme 진단 결과 (null = legacy/없음)")
    val phonemeResults: List<PlacementPhonemeResult>? = null,
)

/**
 * 음소 단위 진단 — placement 가 약점 산출에 쓰는 최소 필드.
 *
 * ``isCorrect=false`` 이고 ``l1Signature`` 가 있는 phoneme 만 집계 대상이 된다.
 * 다른 필드(canonical, realized, syllableIndex 등) 는 BE 가 placement 단계에서
 * 보지 않으므로 받지 않는다.
 */
@Schema(description = "placement 단계 phoneme 결과")
data class PlacementPhonemeResult(
    @Schema(description = "음소 정답 여부", example = "false")
    val isCorrect: Boolean,

    @Schema(description = "L1 signature 키. null = 매칭 없음 또는 정답.", example = "VI_CODA_LIQUID_LOSS")
    val l1Signature: String? = null,
)

package com.barnbarm.coreservice.domain.user.util

/**
 * L1Signature 문자열 → 한국어 라벨 lookup.
 *
 * Source of truth: ``BE/speech-worker/app/adapters/labels.py``의
 * ``L1_SIGNATURE_LABELS`` 사전을 그대로 Kotlin 측에 미러링한 것. 새로운
 * signature가 추가되면 두 파일을 같이 업데이트해야 한다. 향후 W2 정규화
 * 테이블(``user_practice_phonemes``)로 통계가 이전되면 BE만 단독으로 사용
 * 하므로 미러링 부담은 분석 API에 한정된다.
 *
 * 알 수 없는 signature는 ``null`` 을 돌려준다 — 호출 측이 fallback 라벨로
 * 처리한다.
 */
internal object L1SignatureLabels {

    private val LABELS: Map<String, String> = mapOf(
        // 평·경·격 (3-way)
        "ZH_LARYNGEAL_3WAY_CONFUSION" to "평·경·격 구분",
        "JA_LARYNGEAL_3WAY_CONFUSION" to "평·경·격 구분",
        // 종성 폐쇄음
        "ZH_CODA_OBSTRUENT_LOSS" to "종성 폐쇄음",
        // 종성 비음
        "ZH_CODA_NASAL_CONFUSION" to "종성 비음",
        "VI_CODA_NASAL_MERGER" to "종성 비음",
        // ㄹ 발음 (어두/일반)
        "ZH_LIQUID_RETROFLEX" to "ㄹ 발음",
        "JA_LIQUID_LATERAL" to "ㄹ 발음",
        "VI_NORTHERN_R_FRICATIVE" to "ㄹ 발음",
        // 종성 ㄹ
        "VI_CODA_LIQUID_LOSS" to "종성 ㄹ",
        // 모음 합류
        "ZH_VOWEL_EO_O_MERGER" to "ㅓ·ㅗ 구분",
        "JA_VOWEL_EO_O_MERGER" to "ㅓ·ㅗ 구분",
        "ZH_VOWEL_EU_U_MERGER" to "ㅡ·ㅜ 구분",
        "JA_VOWEL_EU_U_MERGER" to "ㅡ·ㅜ 구분",
        "VI_VOWEL_BACK_MERGER" to "후설 모음 구분",
        "VI_VOWEL_HEIGHT_MERGER" to "모음 높이 구분",
        // JA 특화
        "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE" to "모음 첨가",
        "JA_SIBILANT_TENSE_CONFUSION" to "ㅅ·ㅆ 구분",
        "JA_GLIDE_DROP" to "이중모음 활음",
        // VI 특화
        "VI_INITIAL_PLAIN_VOICED" to "어두 평음",
        "VI_TENSE_CONSONANT_FAILURE" to "경음 발음",
        "VI_DIPHTHONG_UI_FAILURE" to "ㅢ 발음",
        // WS3 expansion — ZH
        "ZH_CODA_NASAL_MERGE_N_NG" to "종성 ㄴ·ㅇ 구분",
        "ZH_LIQUID_NASAL_CONFUSION" to "ㄹ·ㄴ 구분",
        "ZH_ASPIRATION_DEFICIT" to "격음 발음",
        "ZH_VOWEL_EO_EU_CONFUSION" to "ㅓ·ㅡ 구분",
        "ZH_FINAL_STOP_RELEASE" to "종성 마무리",
        // WS3 expansion — JA
        "JA_CODA_NASAL_TO_N" to "종성 비음",
        "JA_HEAVY_ASPIRATION" to "평음 발음",
        "JA_TENSE_AS_PLAIN" to "경음 발음",
        "JA_VOWEL_WI_MERGER" to "ㅟ 발음",
        "JA_INITIAL_PLAIN_VOICING" to "어두 평음",
        // WS3 expansion — VI
        "VI_CODA_OBSTRUENT_GLOTTAL" to "종성 폐쇄음",
        "VI_ASPIRATION_DEFICIT" to "격음 발음",
        "VI_DIPHTHONG_SIMPLIFICATION" to "이중모음 활음",
        "VI_SIBILANT_FRICATIVE_FAILURE" to "ㅅ 발음",
        "VI_VOWEL_QUALITY_LAX" to "모음 또렷이",
        "VI_ONSET_LARYNGEAL_OVERSHOOT" to "어두 평음 강화",
        // Cycle-3 expansion — ZH / JA
        "ZH_ONSET_LARYNGEAL_OVERSHOOT" to "어두 평음 강화",
        "ZH_VOWEL_HEIGHT_MERGER" to "모음 높이 구분",
        "JA_CODA_NASAL_OMISSION" to "종성 비음 탈락",
        // Cycle-4 expansion — ZH / JA
        "ZH_GLIDE_DROP" to "이중모음 활음",
        "JA_CODA_NASAL_FRONTING" to "종성 ㄴ·ㅇ 구분",
        "JA_VOWEL_FRONT_MERGER" to "ㅡ·ㅜ·ㅣ 구분",
        // Cycle-5 expansion — ZH / JA
        "ZH_VOWEL_EU_OMISSION" to "ㅡ 탈락",
        "ZH_VOWEL_FRONT_MERGER" to "ㅡ·ㅜ·ㅣ 구분",
        "JA_CODA_NASAL_TO_M" to "종성 비음",
        // ja-epenthesis-uu 후속 — JA 종성 폐쇄음 탈락/모음 첨가
        "JA_CODA_OBSTRUENT_LOSS" to "종성 폐쇄음",
    )

    /** Resolve a Korean label for the given L1 signature. Returns ``null`` when unknown. */
    fun resolve(signature: String?): String? {
        if (signature.isNullOrBlank()) return null
        return LABELS[signature]
    }
}

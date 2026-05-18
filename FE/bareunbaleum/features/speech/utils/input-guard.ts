/**
 * 발음 검색 입력 가드 유틸리티.
 *
 * g2pk2 / ASR 파이프라인은 순수 한글 문장에서만 신뢰도 높은 결과를 낸다.
 * ASCII(영문/숫자) 비중이 높은 문장은 "경고 + 진행 허용" 처리한다.
 *
 * 설계 결정:
 * - 차단(hard-block) 대신 경고(soft-warn) — 학습자가 의도적으로 입력한 경우
 *   선택권을 보장. 단, 순수 ASCII 문장(한글 0자)은 의미 있는 학습이 불가하므로 차단.
 * - 추천 큐(?q=) 자동 진입 경로는 호출측에서 isAutoSearch=true로 우회.
 */

export type InputGuardResult =
    | { status: "ok" }
    | { status: "warn"; message: string }
    | { status: "block"; message: string };

/** 유니코드 완성형 한글 범위 */
const HANGUL_RE = /[가-힣]/g;

/** 공백으로 구분된 영문자·숫자 토큰 */
const ASCII_TOKEN_RE = /[A-Za-z0-9]+/g;

const WARN_MESSAGE =
    "한글 문장으로 연습해 보세요. 영문/숫자가 많은 텍스트는 발음 평가가 정확하지 않을 수 있어요.";

const BLOCK_NO_HANGUL_MESSAGE =
    "한글이 포함된 문장을 입력해 주세요. 영문/숫자만으로는 발음 평가를 진행할 수 없어요.";

const BLOCK_TOO_SHORT_MESSAGE = "발음 연습할 문장을 입력해 주세요.";

const BLOCK_TOO_LONG_MESSAGE = "100자 이하의 문장을 입력해 주세요.";

/**
 * 사용자 입력 텍스트를 검증한다.
 *
 * @param text - 검색창에 입력된 원문 텍스트 (trim 전)
 * @returns InputGuardResult
 *   - "ok"    : 검색 진행 OK
 *   - "warn"  : 경고 토스트 표시 후 진행 허용
 *   - "block" : 검색 차단 + 에러 토스트 표시
 */
export function checkSearchInput(text: string): InputGuardResult {
    const trimmed = text.trim();

    if (trimmed.length === 0) {
        return { status: "block", message: BLOCK_TOO_SHORT_MESSAGE };
    }

    if (trimmed.length > 100) {
        return { status: "block", message: BLOCK_TOO_LONG_MESSAGE };
    }

    const hangulMatches = trimmed.match(HANGUL_RE) ?? [];
    const hangulCount = hangulMatches.length;

    // 한글이 한 글자도 없으면 무조건 차단
    if (hangulCount === 0) {
        return { status: "block", message: BLOCK_NO_HANGUL_MESSAGE };
    }

    const totalChars = trimmed.replace(/\s/g, "").length;
    const hangulRatio = hangulCount / totalChars;

    const asciiTokens = trimmed.match(ASCII_TOKEN_RE) ?? [];
    const asciiTokenCount = asciiTokens.length;

    // 한글 비율 < 60% 또는 ASCII 토큰이 2개 이상이면 경고 (차단하지 않음)
    if (hangulRatio < 0.6 || asciiTokenCount > 1) {
        return { status: "warn", message: WARN_MESSAGE };
    }

    return { status: "ok" };
}

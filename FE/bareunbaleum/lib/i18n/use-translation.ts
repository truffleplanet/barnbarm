"use client";

import { useLearnerL1 } from "@/features/recommendation/utils/use-learner-l1";
import {
    DEFAULT_LOCALE,
    conversationCategoryLabels,
    messages,
    type Locale,
    type MessageKey,
} from "@/lib/i18n/messages";

/**
 * 학습자 국적(L1) → UI 로케일.
 *
 * `useLearnerL1()`(VI/ZH/JA/null)을 재사용한다. 비로그인이거나 국적을 알 수
 * 없으면 `DEFAULT_LOCALE`(한국어). SSR/첫 렌더는 null→한국어로 일관되며,
 * 로그인 사용자는 프로필 로드 후 자기 언어로 전환된다(헤더 닉네임과 동일 패턴).
 */
export function useLocale(): Locale {
    const l1 = useLearnerL1();
    if (l1 === "VI") return "vi";
    if (l1 === "ZH") return "zh";
    if (l1 === "JA") return "ja";
    return DEFAULT_LOCALE;
}

/**
 * UI 문구 번역기. 현재 로케일 문구를 반환하고, 누락 시 한국어로 폴백한다
 * (그래도 없으면 키 자체).
 */
export function useT(): (key: MessageKey) => string {
    const locale = useLocale();
    return (key) => messages[locale][key] ?? messages[DEFAULT_LOCALE][key] ?? key;
}

/**
 * 회화 카테고리 칩 라벨 번역기 (groupId 기준). 알 수 없는 groupId 는 그대로 반환.
 */
export function useConversationCategoryLabel(): (groupId: string) => string {
    const locale = useLocale();
    return (groupId) => {
        const entry = conversationCategoryLabels[groupId as keyof typeof conversationCategoryLabels];
        return entry ? entry[locale] : groupId;
    };
}

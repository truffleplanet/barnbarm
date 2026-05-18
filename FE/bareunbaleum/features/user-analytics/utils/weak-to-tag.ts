import type { RecommendedTag } from "@/features/recommendation/data/sentences";
import type { WeakProcessItem, WeakSignatureItem } from "@/features/user-analytics/types/analytics";

/**
 * 약점 음운 변화 / L1 시그니처를 추천 문장의 ``RecommendedTag`` 로 매핑한다.
 *
 * 마이페이지의 "추천 문장" 카드에서 사용자의 가장 자주 틀린 음운 변화 1~2개를
 * 보고 매칭 태그를 결정한다. 매칭이 없으면 ``null`` 을 돌려보내고,
 * ``RecommendationPanel`` 은 ``tagFilter`` prop 이 null 인 케이스를 "일반 추천" 으로 처리한다.
 *
 * 매핑 규칙:
 * - "ㄹ 발음" / "종성 ㄹ" → ``coda-l`` (받침 ㄹ 자극)
 * - "경음화" / "경음 발음" → ``tense``
 * - 그 외 (비음화 등) → null. 향후 추천 데이터셋 확장 시 케이스를 늘릴 것.
 *
 * L1 시그니처 라벨도 같은 한국어 문자열을 공유하므로 동일 매퍼로 처리 가능하다.
 */
export function pickRecommendationTag(
    weakProcesses: ReadonlyArray<WeakProcessItem>,
    weakSignatures: ReadonlyArray<WeakSignatureItem>,
): RecommendedTag | null {
    const candidates: string[] = [
        ...weakProcesses.slice(0, 2).map((item) => item.type),
        ...weakSignatures.slice(0, 2).map((item) => item.label),
    ];

    for (const label of candidates) {
        const tag = labelToTag(label);
        if (tag) return tag;
    }
    return null;
}

function labelToTag(label: string): RecommendedTag | null {
    // 한국어 라벨 — speech-worker labels.py 와 동일 문자열 (BE 가 채워서 보냄).
    if (label === "ㄹ 발음" || label === "종성 ㄹ") return "coda-l";
    if (label === "경음화" || label === "경음 발음" || label === "경음 발음 강화") return "tense";
    return null;
}

import {
    RECOMMENDED_SENTENCES,
    type LearnerL1,
    type RecommendedSentence,
    type RecommendedTag,
} from "@/features/recommendation/data/sentences";
import type { PlacementWeakSignature } from "@/features/placement/types/placement";

/**
 * placement l1Signature → sentence tags 매핑.
 *
 * 학습자의 placement 약점 시그니처가 문장의 태그와 겹치면 가산점을 준다.
 * - VI_CODA_LIQUID_LOSS → coda-l, vi-challenge
 * - VI_TENSE_CONSONANT_FAILURE → tense, vi-challenge
 * - VI_* 기타 시그니처 → vi-challenge 일반 매칭
 */
const L1_SIGNATURE_TO_TAGS: Record<string, ReadonlyArray<RecommendedTag>> = {
    VI_CODA_LIQUID_LOSS: ["coda-l", "vi-challenge"],
    VI_TENSE_CONSONANT_FAILURE: ["tense", "vi-challenge"],
    VI_VOWEL_LENGTH: [],
    VI_ASPIRATED_LOSS: [],
    VI_INITIAL_LIQUID_LOSS: ["coda-l"],
    ZH_CODA_LOSS: [],
    ZH_VOWEL_MERGE: [],
    JA_VOWEL_CONFUSION: [],
};

/**
 * placement 약점 시그니처 집합에서 문장과 겹치는 태그를 찾아 가산점을 계산한다.
 *
 * 가산점 구성:
 * - 시그니처 매칭 태그가 1개 이상 겹치는 시그니처마다 +8
 * - 전체 누적 상한: +24 (3개 시그니처 분)
 */
function placementScore(
    sentence: RecommendedSentence,
    weakSignatures: PlacementWeakSignature[] | null,
): number {
    if (!weakSignatures || weakSignatures.length === 0) return 0;

    let score = 0;
    const sentenceTags = new Set(sentence.tags);

    for (const sig of weakSignatures) {
        const mappedTags = L1_SIGNATURE_TO_TAGS[sig.l1Signature] ?? [];
        const hasOverlap = mappedTags.some((tag) => sentenceTags.has(tag));
        if (hasOverlap) {
            // 약점 빈도(count)를 반영해 자주 틀린 시그니처에 더 높은 가중치.
            // count는 상한 없는 누적값이므로 log 스케일 적용.
            const freqBonus = Math.min(4, Math.floor(Math.log2(Math.max(1, sig.count))));
            score += 8 + freqBonus;
        }
    }

    // 상한 적용 — L1 baseline(+10)보다 많이 쏠리지 않도록 제한한다.
    return Math.min(score, 24);
}

/**
 * 학습자 L1과 placement 약점을 고려해 추천 문장 라이브러리를 정렬한다.
 *
 * 정렬 규칙:
 * 1. placement 약점 시그니처와 태그가 겹치는 문장에 +8~12 가산점 (빈도 반영).
 * 2. ``userL1``이 주어지면 ``targetL1 === userL1`` 문장에 +10. 그중에서도
 *    ``vi-challenge`` (coda-ㄹ + 경음 복합) 가 있으면 +5.
 * 3. ``common`` 태그 문장은 +3.
 * 4. ``carrier-phrase`` 태그 문장은 +1.
 * 5. 같은 그룹 내에서는 입력 순서(화자 다양성 우선 큐레이션)를 유지.
 *
 * 반환은 새 배열이며 원본 ``RECOMMENDED_SENTENCES``는 변경하지 않는다.
 *
 * @param userL1          로그인된 학습자의 L1 토큰. ``null``이면 L1 가중치 없음.
 * @param weakSignatures  placement 약점 시그니처. ``null``이면 placement 가중치 없음.
 * @returns               정렬된 추천 문장 배열 (전체).
 */
export function rankSentencesForLearner(
    userL1: LearnerL1 | null,
    weakSignatures?: PlacementWeakSignature[] | null,
): RecommendedSentence[] {
    const indexed = RECOMMENDED_SENTENCES.map((sentence, index) => ({ sentence, index }));

    indexed.sort((a, b) => {
        const scoreA = scoreSentence(a.sentence, userL1, weakSignatures ?? null);
        const scoreB = scoreSentence(b.sentence, userL1, weakSignatures ?? null);

        if (scoreA !== scoreB) return scoreB - scoreA;
        return a.index - b.index; // tiebreaker: 원본 순서 유지
    });

    return indexed.map((entry) => entry.sentence);
}

/**
 * 단일 문장의 추천 점수. 높을수록 위에 노출된다.
 *
 * 점수 구성:
 * - placement 약점 시그니처 매칭     : +8~12 (빈도 반영), 상한 +24
 * - ``targetL1 === userL1``          : +10
 * - ``vi-challenge`` (userL1=VI)     : +5
 * - ``common`` 태그                  : +3
 * - ``carrier-phrase`` 태그          : +1
 */
function scoreSentence(
    sentence: RecommendedSentence,
    userL1: LearnerL1 | null,
    weakSignatures: PlacementWeakSignature[] | null,
): number {
    let score = 0;

    // placement 약점 가중치 (L1 baseline보다 먼저 계산)
    score += placementScore(sentence, weakSignatures);

    // L1 가중치
    if (userL1 && sentence.targetL1 === userL1) {
        score += 10;
        if (userL1 === "VI" && sentence.tags.includes("vi-challenge")) {
            score += 5;
        }
    }

    if (sentence.tags.includes("common")) score += 3;
    if (sentence.tags.includes("carrier-phrase")) score += 1;

    return score;
}

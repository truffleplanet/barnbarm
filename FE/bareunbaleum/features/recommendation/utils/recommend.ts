import {
    RECOMMENDED_SENTENCES,
    type LearnerL1,
    type RecommendedSentence,
} from "@/features/recommendation/data/sentences";

/**
 * 학습자 L1을 고려해 추천 문장 라이브러리를 정렬한다.
 *
 * 정렬 규칙:
 * 1. ``userL1``이 주어지면 ``targetL1 === userL1`` 문장에 가산점. 그중에서도
 *    ``vi-challenge`` (coda-ㄹ + 경음 복합) 가 있으면 더 위로.
 * 2. ``common`` 태그 문장은 그 다음 그룹.
 * 3. 같은 그룹 내에서는 입력 순서(doc TOP 30 → 보강 순서)를 유지하여
 *    화자 다양성 우선 큐레이션을 보존.
 *
 * 반환은 새 배열이며 원본 ``RECOMMENDED_SENTENCES``는 변경하지 않는다.
 *
 * @param userL1  로그인된 학습자의 L1 토큰. ``null``이면 일반 추천 순서.
 * @returns       정렬된 추천 문장 배열 (전체).
 */
export function rankSentencesForLearner(
    userL1: LearnerL1 | null,
): RecommendedSentence[] {
    // 입력 순서 보존을 위해 index 보조 키 사용 — Array.sort는 stable이지만
    // 가산점 계산 시 안정성을 명시적으로 보장하기 위해 인덱스 tiebreaker를 둔다.
    const indexed = RECOMMENDED_SENTENCES.map((sentence, index) => ({ sentence, index }));

    indexed.sort((a, b) => {
        const scoreA = scoreSentence(a.sentence, userL1);
        const scoreB = scoreSentence(b.sentence, userL1);

        if (scoreA !== scoreB) return scoreB - scoreA; // 점수 내림차순
        return a.index - b.index; // tiebreaker: 원본 순서 유지
    });

    return indexed.map((entry) => entry.sentence);
}

/**
 * 단일 문장의 추천 점수. 높을수록 위에 노출된다.
 *
 * 점수 구성:
 * - ``targetL1 === userL1``     : +10
 * - ``vi-challenge`` 태그 (userL1=VI일 때만 적용) : +5
 * - ``common`` 태그              : +3
 * - ``carrier-phrase`` 태그      : +1 (대화 연습으로 활용 가능)
 *
 * 점수 0인 문장도 정렬에 포함된다 (보강용 일반 문장).
 */
function scoreSentence(sentence: RecommendedSentence, userL1: LearnerL1 | null): number {
    let score = 0;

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

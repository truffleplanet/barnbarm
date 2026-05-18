/**
 * P2.x — over-surface 완화 유틸.
 *
 * 분석(vi-cohort) 결과 utt당 평균 피드백이 3.86개로 54%가 과잉 노출 zone에
 * 진입했다. 임계값 조정으로는 해결되지 않아 FE Top-N cap을 적용한다. 백엔드
 * 데이터는 그대로 두고 렌더링 시점에만 우선순위 정렬 + clamp 한다.
 *
 * - 1차 정렬: severity (error > warn > info)
 * - 2차 정렬: 원본 등장 순서 (stable)
 * - 사용처: 발음 결과 상세 dialog, 오답노트 카드
 */
import type { PronunciationFeedback } from "@/features/speech/types/pronunciation-result";
import { feedbackTypeToSeverity, type Severity } from "@/features/speech/utils/severity-style";

/** Top-N cap 표준값. 사이클이 바뀌어도 한 곳에서 조정 가능. */
export const FEEDBACK_DISPLAY_LIMIT = 2;

const SEVERITY_RANK: Record<Severity, number> = {
    error: 0,
    warn: 1,
    info: 2,
};

/**
 * severity 우선순위로 안정 정렬한 피드백 배열을 반환한다.
 * 원본 배열은 변경하지 않는다.
 */
export function sortFeedbackBySeverity(feedback: PronunciationFeedback[]): PronunciationFeedback[] {
    return feedback
        .map((item, index) => ({ item, index }))
        .sort((a, b) => {
            const severityDiff =
                SEVERITY_RANK[feedbackTypeToSeverity(a.item.type)] -
                SEVERITY_RANK[feedbackTypeToSeverity(b.item.type)];
            if (severityDiff !== 0) return severityDiff;
            return a.index - b.index;
        })
        .map(({ item }) => item);
}

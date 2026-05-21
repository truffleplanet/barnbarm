/**
 * P3.15 — placement test 문장 큐레이션.
 *
 * 신규 학습자가 진단을 위해 읽어야 하는 5~7 문장. BEGINNER → ADVANCED
 * 점진적 난이도 + L1 자극 문장을 섞었다.
 *
 * 선정 기준 (요약, 상세는 AI/docs/features/placement-test-spec.md):
 *   - 분포: BEGINNER 2, INTERMEDIATE 2, ADVANCED 2, BEGINNER+L1 자극 1
 *   - L1 자극: 종성 ㄹ(VI_CODA_LIQUID_LOSS), 경음(VI_TENSE_CONSONANT_FAILURE),
 *     평·경·격(ZH/JA), 모음 첨가(JA) 등 15개 시그니처 중 핵심 4개를 자극.
 *   - 길이: 짧음(BEGINNER) → 중간(INTERMEDIATE) → 장문(ADVANCED).
 *   - 어휘: 일상 → 격식 → 한자어/복문.
 *
 * sentenceId 는 ``p-{tier}-{seq}`` 형식. tier ∈ beg/int/adv. BE 가 중복 식별 용도로
 * 받기 때문에 안정된 키여야 한다(국제화 시에도 동일).
 *
 * 향후 확장: ZH/JA L2 manifest 통합 시 ZH/JA 학습자 전용 변형 세트 분기.
 */

import type { PlacementSentence } from "@/features/placement/types/placement";

export const PLACEMENT_SENTENCES: PlacementSentence[] = [
    // ── BEGINNER ────────────────────────────────────────────────────────────
    // 짧고 단순. 자주 쓰는 인사/요청 문장. 모두에게 동일 가중치 (targetL1 없음).
    {
        id: "p-beg-01",
        text: "안녕하세요.",
        difficulty: "BEGINNER",
        targetL1: null,
        rationale: "가장 기본적인 인사 표현. 첫 문장으로 부담을 낮춤.",
    },
    {
        id: "p-beg-02",
        text: "물 한 잔 주세요.",
        difficulty: "BEGINNER",
        targetL1: null,
        rationale: "짧은 요청문. 종성 ㄴ/ㄹ 가벼운 자극.",
    },
    // BEGINNER+L1 자극 — 종성 ㄹ 다수 포함 (VI_CODA_LIQUID_LOSS / VI_NORTHERN_R_FRICATIVE)
    {
        id: "p-beg-03-l1",
        text: "내일 일찍 일어날 거예요.",
        difficulty: "BEGINNER",
        targetL1: "VI",
        rationale: "종성 ㄹ 3회 + 어두 평음 ㄴ. VI 종성 탈락 진단용.",
    },
    // ── INTERMEDIATE ────────────────────────────────────────────────────────
    // 일상 표현, 자연스러운 한 문장. 음운 변동 포함.
    {
        id: "p-int-01",
        text: "오늘 날씨가 정말 좋네요.",
        difficulty: "INTERMEDIATE",
        targetL1: null,
        rationale: "비음화/연음 자연스러운 일상 문장. 평·경·격 균형.",
    },
    {
        id: "p-int-02",
        text: "이번 주말에 친구들과 영화를 보러 갈 거예요.",
        difficulty: "INTERMEDIATE",
        targetL1: "JA",
        rationale: "받침이 많은 다음절어 — 일본인의 모음 첨가/탈락 진단 자극.",
    },
    // ── ADVANCED ────────────────────────────────────────────────────────────
    // 한자어 + 격음/경음 복합, 복문 구조. TOPIK 5~6 수준.
    {
        id: "p-adv-01",
        text: "환불 절차에 대해 자세히 안내드리겠습니다.",
        difficulty: "ADVANCED",
        targetL1: "ZH",
        rationale: "격음/경음 다수 한자어 + 격식 표현. ZH 평·경·격 진단.",
    },
    {
        id: "p-adv-02",
        text: "이번 회의 결과를 정리해서 모든 부서에 공유해 주세요.",
        difficulty: "ADVANCED",
        targetL1: null,
        rationale: "긴 복문 + 한자어 어휘. 호흡과 연속 발화 평가.",
    },
];

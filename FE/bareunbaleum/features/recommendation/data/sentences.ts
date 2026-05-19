/**
 * P2.10 — 학습자 진입 화면에 노출할 큐레이션된 추천 문장 라이브러리.
 *
 * 출처: ``AI/docs/aihub-l2-curriculum.md``
 *
 * 큐레이션 조건(상세는 doc §2 참조):
 * - duration: 3–7초
 * - prompt 길이: 8–30자
 * - normalized_diff(prompt, orthographic) ≤ 0.4
 *
 * 필터 적용 후 라이브러리 후보: 15,403건 (전체 67,340 발화 중 22.9%).
 * 이 파일은 그 중에서 학습 컨텐츠 노출용으로 발췌한 정적 번들이다.
 *
 * 카테고리 (``tags`` 배열):
 * - ``common``       : doc §4 화자 다양성 TOP 30 — 모든 학습자에게 표준 컨텐츠로 노출
 * - ``carrier-phrase`` : 질문문 형태 (대화·답변 연습용)
 * - ``coda-l``       : 종성 ㄹ을 포함 → VI 학습자의 ``VI_CODA_LIQUID_LOSS`` 자극
 * - ``tense``        : 경음(ㄲ/ㄸ/ㅃ/ㅉ/ㅆ) onset → ``VI_TENSE_CONSONANT_FAILURE`` 자극
 * - ``vi-challenge`` : doc §7-3 coda-ㄹ + 경음 동시 포함 (고강도 VI 도전)
 *
 * 난이도 라벨 (``difficulty``):
 * - doc §1 Proficiency × TOPIK 매트릭스의 셀 라벨 그대로 따른다.
 * - ``Beginner``     : TOPIK 0–2 권장
 * - ``Intermediate`` : TOPIK 3–4 권장
 * - ``Advance``      : TOPIK 5–6 권장
 * - ``Fluent``       : TOPIK 6+ (희소 — doc 전체 598건)
 *
 * NOTE on L1 coverage:
 *   AIHub L2-Korean v2 manifest의 cohort는 **VI 단독**이라
 *   ``targetL1: "ZH" | "JA"`` 자극 문장은 데이터 부재로 이번 라이브러리에
 *   포함하지 못한다. ZH/JA 학습자는 ``tags: ["common"]`` 일반 추천만 받는다.
 *   ZH/JA L2 manifest 도착 후 동일 큐레이션 파이프라인으로 확장 가능 — 구조는 그대로 사용.
 */

export type RecommendedDifficulty = "Beginner" | "Intermediate" | "Advance" | "Fluent";

export type RecommendedTag =
    | "common"
    | "carrier-phrase"
    | "coda-l"
    | "tense"
    | "vi-challenge";

export type LearnerL1 = "VI" | "ZH" | "JA";

export interface RecommendedSentence {
    /** 학습자가 읽을 한글 문장. doc §3 / §4의 prompt 값 그대로. */
    text: string;
    /** doc §1의 Proficiency 라벨. UI 칩으로 표시. */
    difficulty: RecommendedDifficulty;
    /** doc §1의 TOPIK level. 정렬·필터 보조. ``null``이면 미분류. */
    topikLevel?: number | null;
    /** 카테고리 태그. 정렬·필터 조건 + UI 칩. 적어도 1개 이상. */
    tags: RecommendedTag[];
    /**
     * 특정 L1 학습자에게 가산점이 붙는 약점 자극 문장. ``null``이면
     * 일반 추천(모두에게 동일 가중치).
     *
     * 현재는 VI만 데이터에서 검증됐다. ZH/JA은 manifest 확장 시 채워 넣을 것.
     */
    targetL1?: LearnerL1 | null;
}

/**
 * doc §4의 화자 다양성 TOP 30을 모두 포함하고, §3 셀별 TOP과 §6 음소 커버리지
 * 도전 문장에서 보강. 총 50문장.
 *
 * 정렬은 doc TOP 30 순(화자 수 내림차순) → 셀별 보강 → coda-ㄹ 자극 보강 순서.
 * UI에서는 ``recommendSentences`` 헬퍼가 L1·로그인 여부에 따라 재정렬한다.
 */
export const RECOMMENDED_SENTENCES: RecommendedSentence[] = [
    // ── doc §4 화자 다양성 TOP 30 ────────────────────────────────────────────
    // 모든 학습자에게 노출되는 표준 컨텐츠. coda-ㄹ / 경음 자극 여부는 doc §7 기준.
    {
        text: "내일은 비가 올 리가 없다.",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "휴가 때 어디에 여행 가고 싶어요?",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "그 사람은 매일 샤워를 한다.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["common", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "나는 집 내부 공사를 끝냈다.",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "집들은 참 좋은데 너무 비싸다.",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["common", "coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "좋아하는 음식이 뭐예요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "내가 지금 만나는 사람은 재미가 있다.",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "그 식당은 음식 맛이 좋다고 한다.",
        difficulty: "Intermediate",
        topikLevel: 4,
        tags: ["common", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "이 도시는 도로가 넓다.",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "가족이 몇 명이에요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "지금 어디에 살아요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "무슨 음악을 자주 들어요?",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "시간이 있을 때 보통 뭐 하세요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "오늘 저녁에 뭐 먹을 거예요?",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "무슨 운동을 할 수 있어요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "나는 행복하게 끝나는 영화가 좋다.",
        difficulty: "Intermediate",
        topikLevel: 4,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "책이 책상 위에 있다.",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "저녁 식사를 하고 나서 잠을 잤다.",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common"],
        targetL1: null,
    },
    {
        text: "그 사람이 운전을 할 것 같지 않아.",
        difficulty: "Intermediate",
        topikLevel: 4,
        tags: ["common", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "오늘 뭐 할 거라고 했지?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase", "coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "어떤 음식을 요리할 줄 알아요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "보통 하루에 몇 시간 자요?",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "다음 주말에 뭐 할 거예요?",
        difficulty: "Advance",
        topikLevel: 5,
        tags: ["common", "carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "생일이 며칠이에요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "어느 나라 사람이에요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "돈이 많으면 뭐 하고 싶어요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "지난 생일에 무슨 선물을 받았어요?",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "오늘 아침에 몇 시에 일어났어요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["common", "carrier-phrase"],
        targetL1: null,
    },
    {
        text: "언제 한국어 공부를 시작했어요?",
        difficulty: "Advance",
        topikLevel: 5,
        tags: ["common", "carrier-phrase", "coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "머리를 잘라야 한다.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["common", "coda-l"],
        targetL1: "VI",
    },

    // ── doc §3 셀별 TOP 보강 (TOP 30 미포함 항목) ────────────────────────────
    {
        text: "책상 위에 있는 책을 저한테 건네주시겠어요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "여행 가기 전에 무엇을 준비해야 해요?",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["carrier-phrase"],
        targetL1: null,
    },

    // ── doc §6 / §7 추가 coda-ㄹ + 경음 자극 문장 (VI 도전) ──────────────────
    // doc §7-1에서 명시된 예시를 그대로 포함. doc §7-3 (coda-ㄹ ≥2 + 경음) 패턴.
    {
        text: "친구가 일찍 일어났어요.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "주말에 빨래를 했어요.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "물을 한 잔 마시고 싶어요.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "오늘은 날씨가 정말 좋아요.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },
    {
        text: "한국어를 공부하는 게 재미있어요.",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "주말에는 보통 무엇을 해요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "지하철로 학교에 갑니다.",
        difficulty: "Beginner",
        topikLevel: 1,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "내일 일찍 일어나야 해요.",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["coda-l", "tense", "vi-challenge"],
        targetL1: "VI",
    },

    // ── doc §3 고급 (Advance × TOPIK 5–6) 보강 ──────────────────────────────
    {
        text: "환경 보호를 위해 우리가 할 수 있는 일은 무엇입니까?",
        difficulty: "Advance",
        topikLevel: 5,
        tags: ["carrier-phrase", "coda-l"],
        targetL1: "VI",
    },
    {
        text: "그 책은 읽을수록 새로운 의미가 보입니다.",
        difficulty: "Advance",
        topikLevel: 6,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "경제 상황이 점점 더 어려워지고 있다.",
        difficulty: "Advance",
        topikLevel: 5,
        tags: [],
        targetL1: null,
    },
    {
        text: "전통 음악을 듣는 것을 좋아합니다.",
        difficulty: "Advance",
        topikLevel: 5,
        tags: ["coda-l"],
        targetL1: "VI",
    },
    {
        text: "이 문제를 어떻게 해결할 수 있을까요?",
        difficulty: "Intermediate",
        topikLevel: 4,
        tags: ["carrier-phrase", "coda-l"],
        targetL1: "VI",
    },

    // ── 추가 일반 추천 (carrier-phrase 다양화) ──────────────────────────────
    {
        text: "취미가 뭐예요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["carrier-phrase"],
        targetL1: null,
    },
    {
        text: "한국 음식 중에서 뭐가 제일 맛있어요?",
        difficulty: "Beginner",
        topikLevel: 2,
        tags: ["carrier-phrase", "tense"],
        targetL1: null,
    },
    {
        text: "오늘 기분이 어때요?",
        difficulty: "Beginner",
        topikLevel: 0,
        tags: ["carrier-phrase"],
        targetL1: null,
    },
    {
        text: "한국어를 배운 지 얼마나 됐어요?",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["carrier-phrase"],
        targetL1: null,
    },
    {
        text: "내년에는 무엇을 하고 싶어요?",
        difficulty: "Intermediate",
        topikLevel: 3,
        tags: ["carrier-phrase"],
        targetL1: null,
    },
];

/**
 * Locale-stable safe length getter for the bundle. Useful for telemetry / dev panels.
 *
 * @returns 라이브러리에 담긴 추천 문장 총 개수.
 */
export function getRecommendedSentenceCount(): number {
    return RECOMMENDED_SENTENCES.length;
}

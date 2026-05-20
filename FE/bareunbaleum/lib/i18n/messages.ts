/**
 * 경량 UI 다국어 사전.
 *
 * 이 앱은 UI 대부분이 한국어이고, 학습 콘텐츠(연습 문장·발음)는 항상 한국어로
 * 유지한다. 여기서 다루는 건 "원래 영어로 노출되던 소수의 UI 문구"뿐이다 —
 * 홈 화면 배지와 회화 카테고리 칩. 학습자 국적(VI/ZH/JA)에 맞춰 보여주고,
 * 국적을 모르면(비로그인 등) 한국어(`DEFAULT_LOCALE`)로 폴백한다.
 *
 * 규모가 작아 별도 i18n 라이브러리 없이 단순 사전 + 훅으로 처리한다.
 * 로케일 판별은 기존 `useLearnerL1()`(국적→L1)을 재사용한다.
 *
 * ⚠️ vi/zh/ja 문구는 초안이다. 배포 전 네이티브 검수 권장.
 */

export type Locale = "ko" | "vi" | "zh" | "ja";

/** 국적 미상(비로그인 포함) 시 기본 로케일. */
export const DEFAULT_LOCALE: Locale = "ko";

/**
 * UI 문구 사전. `ko` 가 기본/폴백이며 모든 로케일이 동일 키를 가져야 한다
 * (`satisfies`로 강제). 키 추가 시 4개 로케일 모두 채울 것.
 */
export const messages = {
    ko: {
        "home.step.listen": "듣기",
        "home.step.record": "녹음",
        "home.step.analyze": "분석",
        "home.badge.trainer": "AI 한국어 발음 트레이너",
        "home.badge.analysis": "발음 분석",
        "home.badge.reviewNote": "오답노트",
    },
    vi: {
        "home.step.listen": "Nghe",
        "home.step.record": "Ghi âm",
        "home.step.analyze": "Phân tích",
        "home.badge.trainer": "Luyện phát âm tiếng Hàn bằng AI",
        "home.badge.analysis": "Phân tích phát âm",
        "home.badge.reviewNote": "Sổ lỗi sai",
    },
    zh: {
        "home.step.listen": "听",
        "home.step.record": "录音",
        "home.step.analyze": "分析",
        "home.badge.trainer": "AI 韩语发音训练",
        "home.badge.analysis": "发音分析",
        "home.badge.reviewNote": "错题本",
    },
    ja: {
        "home.step.listen": "リスニング",
        "home.step.record": "録音",
        "home.step.analyze": "分析",
        "home.badge.trainer": "AI 韓国語発音トレーナー",
        "home.badge.analysis": "発音分析",
        "home.badge.reviewNote": "間違いノート",
    },
} satisfies Record<Locale, Record<string, string>>;

/** 사전 키 (한국어 키 집합 기준). */
export type MessageKey = keyof (typeof messages)["ko"];

/**
 * 회화 카테고리 칩 라벨 (groupId → locale).
 *
 * 칩 바로 아래에 한국어 `title`(예: "쇼핑/구매")이 따로 노출되므로, ko 는
 * 중복을 피해 짧은 형태로 둔다. 원래 칩에 노출되던 영어 enum(SHOPPING 등)을
 * 대체한다.
 *
 * ⚠️ vi/zh/ja 는 초안 — 네이티브 검수 권장.
 */
export const conversationCategoryLabels = {
    shopping: { ko: "쇼핑", vi: "Mua sắm", zh: "购物", ja: "ショッピング" },
    emergency: { ko: "응급", vi: "Khẩn cấp", zh: "紧急", ja: "緊急" },
    directions: { ko: "길찾기", vi: "Hỏi đường", zh: "问路", ja: "道案内" },
    transportation: { ko: "교통", vi: "Giao thông", zh: "交通", ja: "交通・移動" },
    medical: { ko: "의료", vi: "Y tế", zh: "医疗", ja: "医療・病院" },
    accommodation: { ko: "숙박", vi: "Lưu trú", zh: "住宿", ja: "宿泊" },
    banking: { ko: "은행", vi: "Ngân hàng", zh: "银行", ja: "銀行・金融" },
    work_and_school: { ko: "직장/학교", vi: "Công việc/Trường học", zh: "工作/学校", ja: "職場・学校" },
    leisure: { ko: "여가", vi: "Giải trí", zh: "休闲", ja: "余暇・趣味" },
} satisfies Record<string, Record<Locale, string>>;

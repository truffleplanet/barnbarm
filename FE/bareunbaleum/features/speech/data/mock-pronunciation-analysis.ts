import type { PronunciationAnalysisResponse } from "@/features/speech/types/pronunciation-result";

export const mockPronunciationAnalysis: PronunciationAnalysisResponse = {
    isSuccess: true,
    message: "요청에 성공하였습니다.",
    result: [
        {
            standardPronunciation: "오늘",
            userPronunciation: "오늘",
            isCorrect: false,
            feedback: [
                {
                    type: "음운 변동",
                    content: "[음운] '오늘'은 '오-늘'로 정확히 발음해야 하지만 '오늘'로 발음되었습니다. 받침 ㄴ 발음을 명확히 구분하는 연습이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "날씨가",
            userPronunciation: "날씨가",
            isCorrect: true,
            feedback: [],
        },
        {
            standardPronunciation: "정말",
            userPronunciation: "정말",
            isCorrect: true,
            feedback: [],
        },
        {
            standardPronunciation: "좋아서",
            userPronunciation: "조아서",
            isCorrect: false,
            feedback: [
                {
                    type: "연음 법칙",
                    content: "[연음] '좋아서'는 '조-아서'로 자연스럽게 이어져야 하지만 '조아서'로 단순화되었습니다. ㅎ 탈락과 모음 연결을 구분하는 연습이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "공원에",
            userPronunciation: "공워네",
            isCorrect: false,
            feedback: [
                {
                    type: "연음 법칙",
                    content: "[연음] '공원에'는 '공워네'로 자연스럽게 이어지지만, 발음 흐름을 명확히 인지하고 연습하는 것이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "산책을",
            userPronunciation: "산채글",
            isCorrect: false,
            feedback: [
                {
                    type: "연음 법칙",
                    content: "[연음] '산책을'은 '산채글'로 이어지며 발음되지만, 자음 결합 과정에서 발음을 또렷하게 유지하는 연습이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "나갔습니다",
            userPronunciation: "나갓씀니다",
            isCorrect: false,
            feedback: [
                {
                    type: "된소리 되기",
                    content: "[된소리] '나갔습니다'는 '나갇씀니다'처럼 된소리 현상이 나타날 수 있으나, 표준 발음을 인지하고 정확히 발음하는 연습이 필요합니다.",
                },
            ],
        },
    ],
};

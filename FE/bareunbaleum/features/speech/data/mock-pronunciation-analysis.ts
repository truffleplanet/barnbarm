import type { PronunciationAnalysisResponse } from "@/features/speech/types/pronunciation-result";

export const mockPronunciationAnalysis: PronunciationAnalysisResponse = {
    isSuccess: true,
    message: "발음 분석이 완료되었습니다.",
    result: [
        {
            standardPronunciation: "오늘",
            userPronunciation: "오널",
            isCorrect: false,
            feedback: [
                {
                    type: "음운",
                    content: "[음운] '오늘'은 '오-늘'로 정확히 발음해야 하지만 '오늘'로 발음되었습니다. 받침 ㄴ 발음을 명확히 구분하는 연습이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "공원에",
            userPronunciation: "공워네",
            isCorrect: false,
            feedback: [
                {
                    type: "연음",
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
                    type: "연음",
                    content: "[연음] '산책을'은 '산채글'로 이어지며 발음되지만, 자음 결합 과정에서 발음을 또렷하게 유지하는 연습이 필요합니다.",
                },
            ],
        },
        {
            standardPronunciation: "나갔습니다",
            userPronunciation: "나갇씀니다",
            isCorrect: false,
            feedback: [
                {
                    type: "된소리",
                    content: "[된소리] '나갔습니다'는 '나갇씀니다'처럼 된소리 현상이 나타날 수 있으나, 표준 발음을 인지하고 정확히 발음하는 연습이 필요합니다.",
                },
            ],
        },
    ],
};

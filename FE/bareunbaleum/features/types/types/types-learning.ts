export type ScreenMode = "category" | "intro" | "practice" | "review";

export type PronunciationType = {
    id: string;
    label: string;
    summary: string;
    description: string;
    examples: string[];
    available: boolean;
};

export type PracticeItem = {
    word: string;
    pronunciation: string;
    userPronunciation: string;
    analysisText: string;
    correction: {
        original: string;
        corrected: string;
        explanation: string;
    };
};

export type PracticeReview = {
    isCorrect: boolean;
    word: string;
    correctPronunciation: string;
    userPronunciation: string;
    analysisText: string;
    correction: {
        original: string;
        corrected: string;
        explanation: string;
    };
};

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
    practiceId: number;
    word: string;
    pronunciation: string;
};

export type PracticeReview = {
    word: string;
    correctPronunciation: string;
    userPronunciation?: string;
    resultText?: string;
};

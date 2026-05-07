export interface PronunciationFeedback {
    type: string;
    content: string;
}

export interface PronunciationResultItem {
    original?: string;
    standardPronunciation: string;
    userPronunciation: string;
    isCorrect: boolean;
    feedback: PronunciationFeedback[];
}

export interface PronunciationAnalysisResponse {
    isSuccess: boolean;
    message: string;
    result: PronunciationResultItem[];
}

export interface SpeechRecordRequestResult {
    jobId: string;
}

export type SpeechRecordProcessingStatus = "PENDING" | "TRANSCRIBING" | "EVALUATING";

export interface SpeechRecordPendingResult {
    status: SpeechRecordProcessingStatus;
}

export interface SpeechRecordCompletedResult {
    original: string;
    standardPronunciation: string;
    userPronunciation: string;
    isCorrect: boolean;
    type?: string;
    content?: string;
}

export type SpeechRecordResult = SpeechRecordPendingResult | SpeechRecordCompletedResult | string;

export interface PronunciationFeedback {
  type: string;
  content: string;
}

export interface PronunciationResultItem {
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

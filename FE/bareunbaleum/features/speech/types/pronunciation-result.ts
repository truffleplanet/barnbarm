export interface PronunciationFeedback {
    type: string;
    content: string;
}

/**
 * WS0 contract — per-phoneme diagnosis surfaced to FE for jamo-level UI.
 * Filled by the speech-worker feedback adapter (WS1) and threaded through
 * BE unchanged (WS4). Optional everywhere so legacy payloads stay valid.
 */
export interface PhonemeResult {
    /** Target jamo or syllable fragment, e.g. "ㄴ". */
    canonical: string;
    /** Realized jamo. ``null`` when the phoneme was omitted. */
    realized: string | null;
    isCorrect: boolean;
    /** 0-based syllable index inside the parent word. */
    syllableIndex: number;
    /**
     * ``ErrorForm`` enum value when ``isCorrect === false``. One of
     * ``"SUBSTITUTION" | "OMISSION" | "INSERTION" | "DISTORTION"``. ``null``
     * when correct.
     */
    errorForm: string | null;
    /**
     * ``L1Signature`` enum value when a learner-L1 pattern matched
     * (e.g. ``"VI_CODA_LIQUID_LOSS"``). ``null`` otherwise.
     */
    l1Signature: string | null;
}

/**
 * Utterance-level notice that replaces the deprecated "(불명확)" sentinel.
 * When the speech-worker's utterance guard fires, the first word in the
 * response carries this notice; FE should branch UI on ``type``.
 */
export interface ReadingPerformanceNotice {
    /**
     * Reason key. Initial set: ``"reading_performance" | "audio_off_script"``.
     * Future values may be added by WS1; treat as opaque string and fall
     * back to ``message`` for unknowns.
     */
    type: string;
    /** Korean-localized text safe to display directly. */
    message: string;
}

export interface SpeechBookmarkRequest {
    original: string;
    standardPronunciation: string;
    userPronunciation: string;
    feedback: PronunciationFeedback[];
}

export interface SpeechBookmarkItem {
    id: number;
    original: string;
    standardPronunciation: string;
    userPronunciation: string;
    feedback: PronunciationFeedback[];
    createdAt: string;
}

export interface PronunciationResultItem {
    original?: string;
    standardPronunciation: string;
    userPronunciation: string;
    isCorrect: boolean;
    feedback: PronunciationFeedback[];
    /**
     * Phoneme-level diagnoses (WS0). ``undefined`` on legacy payloads;
     * present on responses produced after the speech-worker fills the
     * field (WS1) and BE threads it through (WS4).
     */
    phonemeResults?: PhonemeResult[];
    /**
     * Utterance-level surface 한글 reconstruction of the learner's
     * recording (WS0). Filled by the AI pipeline (WS2) so FE can show
     * "what I actually said" alongside ``userPronunciation``.
     */
    recognizedText?: string;
    /** WS0 — utterance guard notice; see {@link ReadingPerformanceNotice}. */
    notice?: ReadingPerformanceNotice;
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

export type SpeechRecordCompletedResult = PronunciationResultItem[];

export type SpeechRecordResult = SpeechRecordPendingResult | SpeechRecordCompletedResult | string;

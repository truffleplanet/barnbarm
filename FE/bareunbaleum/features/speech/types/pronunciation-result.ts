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
    /**
     * Per-phoneme posterior probability ``[0, 1]`` from the AI scoring
     * stage when available. Low values (<0.55) indicate that the model
     * was uncertain about its diagnosis; FE surfaces a "확신 낮음" chip.
     * Currently the BE/AI ``PhonemeResult`` schema doesn't carry posterior
     * — this field stays optional so the UI degrades cleanly until that
     * passthrough lands.
     */
    posterior?: number | null;
}

/**
 * Utterance-level notice surfaced when the speech-worker utterance guard fires.
 * The first word in the response carries this notice; FE branches UI on ``type``.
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
    /** WS0 — phoneme-level 진단. BE는 optional로 받아 feedback_json에 저장. */
    phonemeResults?: PhonemeResult[];
    /** WS0 — K-SAMPA→한글 재구성. BE는 optional로 받음. */
    recognizedText?: string;
    /** WS0 — utterance-level 진단 안내. */
    notice?: ReadingPerformanceNotice;
}

export interface SpeechBookmarkItem {
    id: number;
    original: string;
    standardPronunciation: string;
    userPronunciation: string;
    feedback: PronunciationFeedback[];
    createdAt: string;
    /** P2.11 — 직전 시도 발음. 첫 저장(attemptCount=1) 시 null. */
    previousUserPronunciation?: string | null;
    /** P2.11 — 누적 시도 횟수. 최초 저장 = 1. */
    attemptCount?: number;
    /** P2.11 — 마지막 retry 시각 (ISO). 최초 저장 시 null. */
    lastAttemptedAt?: string | null;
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
    result: unknown;
}

export interface SpeechRecordRequestResult {
    jobId: string;
}

export type SpeechRecordProcessingStatus = "PENDING" | "TRANSCRIBING" | "EVALUATING";

export interface SpeechRecordPendingResult {
    status: SpeechRecordProcessingStatus;
}

/**
 * One minimal-pair / similar-word practice entry.
 *
 * Mirrors ``DrillPairResponse`` from BE/speech-worker and the
 * ``DrillPair`` schema in AI/packages/common. ``exampleWords`` are
 * clickable — each word navigates to ``/speech?q=<word>``.
 */
export interface DrillPair {
    /** Target phoneme/jamo (K-SAMPA or 한글). */
    canonical: string;
    /** Erroneous realization the learner produced. */
    realized: string;
    /** Minimal-pair / similar-word list for this contrast. */
    exampleWords: string[];
}

/**
 * Completed speech evaluation result.
 *
 * ``wordResults`` is the per-word pronunciation breakdown.
 * ``drills`` is the optional utterance-level practice set emitted by
 * the feedback pipeline; absent on legacy jobs or when no contrasts
 * were diagnosed.
 *
 * Legacy wire shape: plain ``PronunciationResultItem[]``.
 * New wire shape: ``{ wordResults: PronunciationResultItem[]; drills?: DrillPair[] | null }``.
 * The normalizer in ``speech-page-client.tsx`` handles both forms.
 */
export interface SpeechRecordCompletedResult {
    wordResults: PronunciationResultItem[];
    drills?: DrillPair[] | null;
}

export type SpeechRecordResult = SpeechRecordPendingResult | SpeechRecordCompletedResult | PronunciationResultItem[] | string;

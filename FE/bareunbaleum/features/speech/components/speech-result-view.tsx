"use client";

import type { RefObject } from "react";
import { ArrowLeft, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { SpeechGuidePanel } from "@/features/speech/components/speech-guide-panel";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import { SpeechSelectionPanel } from "@/features/speech/components/speech-selection-panel";
import type { DrillPair, PronunciationResultItem, SpeechBookmarkItem } from "@/features/speech/types/pronunciation-result";

interface SpeechResultViewProps {
    currentText: string;
    originalText: string;
    pronunciationText: string;
    dragSelectedText: string;
    hasRecorded: boolean;
    isDragApplied: boolean;
    isEvaluating: boolean;
    isShowingEvaluationComplete: boolean;
    evaluationStatusText: string;
    evaluationError: string;
    pronunciationResults: PronunciationResultItem[];
    pronunciationDrills: DrillPair[];
    recordingState: "idle" | "recording" | "review" | "complete";
    recordedAudioUrl: string | null;
    recordedDurationMs: number;
    recordedFileLabel: string;
    recordingElapsedMs: number;
    recordingError: string;
    /**
     * P2.11 — 오답노트 "다시 풀기" 진입 시 채워진다. 결과 화면 상단 배너에
     * 이전 사용자 발음을 보여줘 학습 루프를 닫는다. null이면 일반 검색.
     */
    retryBookmark?: SpeechBookmarkItem | null;
    searchTextRef: RefObject<HTMLParagraphElement | null>;
    onBack: () => void;
    onTextSelect: () => void;
    onClearSelectedText: () => void;
    onAnalyzeSelectedText: () => void;
    onGuideListen: () => void;
    onRecord: () => void;
    onConfirmRecording: () => void;
    onRetryRecording: () => void;
    /** 빈 결과에서 "넘어가기" — SpeechRecordingPanel으로 전달 */
    onSkip?: () => void;
}

export function SpeechResultView({
    currentText,
    originalText,
    pronunciationText,
    dragSelectedText,
    hasRecorded,
    isDragApplied,
    isEvaluating,
    isShowingEvaluationComplete,
    evaluationStatusText,
    evaluationError,
    pronunciationResults,
    pronunciationDrills,
    recordingState,
    recordedAudioUrl,
    recordedDurationMs,
    recordedFileLabel,
    recordingElapsedMs,
    recordingError,
    retryBookmark,
    searchTextRef,
    onBack,
    onTextSelect,
    onClearSelectedText,
    onAnalyzeSelectedText,
    onGuideListen,
    onRecord,
    onConfirmRecording,
    onRetryRecording,
    onSkip,
}: SpeechResultViewProps) {
    return (
        <div className="space-y-6">
            <div className="flex items-center gap-4">
                <Button
                    variant="ghost"
                    size="icon"
                    onClick={onBack}
                    aria-label={isDragApplied ? "원래 문장으로 돌아가기" : "검색 화면으로 돌아가기"}
                    title={isDragApplied ? "원래 문장으로 돌아가기" : "검색 화면으로 돌아가기"}
                    className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
                >
                    <ArrowLeft className="h-5 w-5" />
                </Button>
                <span className="text-sm text-[var(--color-text-secondary)]">
                    {isDragApplied ? "부분 선택 발음 분석" : "검색 결과와 발음 분석 가이드"}
                </span>
            </div>

            {/* P2.11 — 오답노트에서 "다시 풀기"로 진입했을 때만 노출되는 미니 배너.
                이전 발음을 함께 보여 학습 맥락을 유지한다. */}
            {retryBookmark && (
                <div className="rounded-2xl border border-[var(--color-brown-300)] bg-[var(--color-primary-100)] p-4 shadow-[0_4px_12px_rgba(91,58,41,0.04)]">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                        <div className="flex items-start gap-2">
                            <RotateCcw className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-brown-500)]" />
                            <div className="space-y-0.5">
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                                    북마크 #{retryBookmark.id} 다시 풀기 중
                                </p>
                                {retryBookmark.userPronunciation && (
                                    <p className="font-pretendard text-xs text-[var(--color-text-secondary)]">
                                        이전 발음:&nbsp;
                                        <span className="font-semibold text-[var(--color-error)]">
                                            {retryBookmark.userPronunciation}
                                        </span>
                                    </p>
                                )}
                            </div>
                        </div>
                    </div>
                </div>
            )}

            <SpeechSelectionPanel
                currentText={currentText}
                originalText={originalText}
                isDragApplied={isDragApplied}
                dragSelectedText={dragSelectedText}
                searchTextRef={searchTextRef}
                onTextSelect={onTextSelect}
                onClearSelectedText={onClearSelectedText}
                onAnalyzeSelectedText={onAnalyzeSelectedText}
            />

            <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <SpeechGuidePanel currentText={currentText} pronunciationText={pronunciationText} isDragApplied={isDragApplied} onListen={onGuideListen} />
                <SpeechRecordingPanel
                    hasRecorded={hasRecorded}
                    isEvaluating={isEvaluating}
                    isShowingEvaluationComplete={isShowingEvaluationComplete}
                    recordingState={recordingState}
                    isDragApplied={isDragApplied}
                    evaluationStatusText={evaluationStatusText}
                    evaluationError={evaluationError}
                    pronunciationResults={pronunciationResults}
                    pronunciationDrills={pronunciationDrills}
                    recordedAudioUrl={recordedAudioUrl}
                    recordedDurationMs={recordedDurationMs}
                    recordedFileLabel={recordedFileLabel}
                    recordingElapsedMs={recordingElapsedMs}
                    recordingError={recordingError}
                    retryBookmark={retryBookmark}
                    onRecord={onRecord}
                    onConfirmRecording={onConfirmRecording}
                    onRetryRecording={onRetryRecording}
                    onSkip={onSkip}
                />
            </div>
        </div>
    );
}

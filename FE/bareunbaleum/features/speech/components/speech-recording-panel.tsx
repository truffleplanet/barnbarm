"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, FileAudio, Pause, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { AnalysisProgress } from "@/components/analysis-progress";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { PronunciationResultList } from "@/features/speech/components/speech-pronunciation-result-list";
import type { DrillPair, PronunciationResultItem } from "@/features/speech/types/pronunciation-result";

interface SpeechRecordingPanelProps {
    hasRecorded: boolean;
    isEvaluating: boolean;
    isShowingEvaluationComplete: boolean;
    recordingState: "idle" | "recording" | "review" | "complete";
    isDragApplied: boolean;
    evaluationStatusText: string;
    evaluationError: string;
    pronunciationResults: PronunciationResultItem[];
    pronunciationDrills: DrillPair[];
    recordedAudioUrl: string | null;
    recordedDurationMs: number;
    recordedFileLabel: string;
    recordingElapsedMs: number;
    recordingError: string;
    /** P2.11 — retry mode 시 dialog 비교 뷰를 위해 직전 시도 정보 전달. */
    retryBookmark?: { previousUserPronunciation?: string | null; attemptCount?: number } | null;
    onRecord: () => void;
    onConfirmRecording: () => void;
    onRetryRecording: () => void;
    /** 빈 결과 화면에서 "넘어가기" CTA 콜백. 미제공 시 버튼 미표시. */
    onSkip?: () => void;
}

export function SpeechRecordingPanel({
    hasRecorded,
    isEvaluating,
    isShowingEvaluationComplete,
    recordingState,
    isDragApplied,
    evaluationStatusText,
    evaluationError,
    pronunciationResults,
    pronunciationDrills,
    recordedAudioUrl,
    recordedDurationMs,
    recordedFileLabel,
    recordingElapsedMs,
    recordingError,
    retryBookmark,
    onRecord,
    onConfirmRecording,
    onRetryRecording,
    onSkip,
}: SpeechRecordingPanelProps) {
    const audioRef = useRef<HTMLAudioElement | null>(null);
    const [isPlaying, setIsPlaying] = useState(false);
    const [playbackProgress, setPlaybackProgress] = useState(0);
    const [showCompletionContent, setShowCompletionContent] = useState(false);
    const hasPronunciationResults = pronunciationResults.length > 0;

    const formattedDuration = useMemo(() => {
        const totalSeconds = Math.max(1, Math.round(recordedDurationMs / 1000));
        const minutes = Math.floor(totalSeconds / 60);
        const seconds = totalSeconds % 60;
        return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    }, [recordedDurationMs]);

    const formattedElapsed = useMemo(() => {
        const totalSeconds = Math.max(0, Math.floor(recordingElapsedMs / 1000));
        const minutes = Math.floor(totalSeconds / 60);
        const seconds = totalSeconds % 60;
        return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    }, [recordingElapsedMs]);

    useEffect(() => {
        const audio = audioRef.current;
        if (!audio) return;

        const handleTimeUpdate = () => {
            if (!audio.duration || Number.isNaN(audio.duration)) return;
            setPlaybackProgress((audio.currentTime / audio.duration) * 100);
        };

        const handleEnded = () => {
            setIsPlaying(false);
            setPlaybackProgress(100);
        };

        const handlePause = () => {
            setIsPlaying(false);
        };

        audio.addEventListener("timeupdate", handleTimeUpdate);
        audio.addEventListener("ended", handleEnded);
        audio.addEventListener("pause", handlePause);

        return () => {
            audio.removeEventListener("timeupdate", handleTimeUpdate);
            audio.removeEventListener("ended", handleEnded);
            audio.removeEventListener("pause", handlePause);
        };
    }, [recordedAudioUrl]);

    useEffect(() => {
        setIsPlaying(false);
        setPlaybackProgress(0);
        if (audioRef.current) {
            audioRef.current.pause();
            audioRef.current.currentTime = 0;
        }
    }, [recordedAudioUrl]);

    useEffect(() => {
        if (!isShowingEvaluationComplete) {
            setShowCompletionContent(false);
            return;
        }

        const frameId = window.requestAnimationFrame(() => {
            setShowCompletionContent(true);
        });

        return () => window.cancelAnimationFrame(frameId);
    }, [isShowingEvaluationComplete]);

    const handlePlaybackToggle = async () => {
        const audio = audioRef.current;
        if (!audio || !recordedAudioUrl) return;

        if (isPlaying) {
            audio.pause();
            return;
        }

        if (audio.currentTime >= audio.duration && Number.isFinite(audio.duration)) {
            audio.currentTime = 0;
        }

        try {
            await audio.play();
            setIsPlaying(true);
        } catch {
            setIsPlaying(false);
        }
    };

    const renderCompletionState = () => (
        <div
            className={`flex min-h-[320px] w-full flex-col items-center justify-center gap-4 rounded-3xl border border-[var(--color-border)] bg-white/85 px-6 text-center shadow-[0_12px_30px_rgba(91,58,41,0.08)] transition-all duration-700 ease-out ${
                showCompletionContent ? "translate-y-0 scale-100 opacity-100" : "translate-y-4 scale-[0.985] opacity-0"
            }`}
        >
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[var(--color-success)]/15 text-[var(--color-success)]">
                <CheckCircle2 className="h-9 w-9" />
            </div>
            <div className="space-y-2">
                <p className="font-pretendard text-2xl font-bold text-[var(--color-text-primary)]">분석이 완료되었습니다</p>
                <p className="text-sm text-[var(--color-text-secondary)]">잠시 후 피드백 결과를 보여드릴게요.</p>
            </div>
        </div>
    );

    const renderRecordingReview = () => (
        <>
            {recordingState !== "review" && <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음을 시작해보세요.</p>}

            {recordingState === "review" ? (
                <div className="w-full max-w-sm rounded-2xl border border-[var(--color-border)] bg-white/85 p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.75)]">
                    <div className="mb-4 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                            <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[rgba(156,171,111,0.16)] text-[#7a5535]">
                                <FileAudio className="h-5 w-5" />
                            </div>
                            <div>
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">녹음한 음성을 확인해보세요</p>
                                <p className="text-xs text-[var(--color-text-secondary)]">분석 전에 재생해서 발음 상태를 다시 들을 수 있어요.</p>
                            </div>
                        </div>
                    </div>

                    <div className="flex items-center gap-3 rounded-xl border border-[rgba(122,85,53,0.12)] bg-[#fffaf0] px-3 py-3">
                        <button
                            type="button"
                            onClick={() => void handlePlaybackToggle()}
                            disabled={!recordedAudioUrl}
                            className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] transition hover:bg-[var(--color-brown-300)] disabled:cursor-not-allowed disabled:opacity-50"
                        >
                            {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
                        </button>

                        <div className="flex-1">
                            <div className="mb-2 h-2 overflow-hidden rounded-full bg-[rgba(122,85,53,0.12)]">
                                <div className="h-full rounded-full bg-[var(--color-brown-300)] transition-[width]" style={{ width: `${Math.max(playbackProgress, 8)}%` }} />
                            </div>
                            <div className="flex items-center justify-between text-xs text-[var(--color-text-secondary)]">
                                <span>{recordedFileLabel}</span>
                                <span>{formattedDuration}</span>
                            </div>
                        </div>
                    </div>

                    <audio ref={audioRef} src={recordedAudioUrl ?? undefined} preload="metadata" className="hidden" />
                </div>
            ) : (
                <div className="relative w-full max-w-sm">
                    <AudioVisualizer active={recordingState === "recording"} className="max-w-sm" />
                    {recordingState === "recording" && (
                        <div className="pointer-events-none absolute right-4 top-3 rounded-full bg-[rgba(122,85,53,0.08)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-secondary)]">
                            {formattedElapsed}
                        </div>
                    )}
                </div>
            )}

            {recordingState !== "review" && (
                <div className="mt-8">
                    <RecordButton state={recordingState} onClick={onRecord} size="lg" />
                </div>
            )}

            {recordingState === "review" ? (
                <div className="mt-8 flex flex-col items-center gap-3 w-full max-w-sm">
                    {!isEvaluating && (
                        <p className="text-sm text-[var(--color-text-secondary)]">녹음이 괜찮다면 발음 분석을 시작해보세요.</p>
                    )}
                    {/* 발음 분석 파이프라인 진행 상황 시각화 */}
                    <AnalysisProgress
                        isActive={isEvaluating}
                        statusText={evaluationStatusText || undefined}
                        className="w-full"
                    />
                    {!isEvaluating && (
                        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
                            <Button onClick={onConfirmRecording} className="bg-[var(--color-success)] text-white hover:bg-[color-mix(in_srgb,var(--color-success)_92%,black)]">
                                확인
                            </Button>
                            <Button variant="outline" onClick={onRetryRecording} className="border-[var(--color-border)] bg-[#fffdf5]">
                                다시 녹음하기
                            </Button>
                        </div>
                    )}
                </div>
            ) : (
                <p className="mt-8 text-sm text-[var(--color-text-secondary)]">
                    {recordingState === "recording" ? "녹음 중..." : evaluationError || recordingError || (isEvaluating ? evaluationStatusText : "녹음은 30초 이내로만 가능해요.")}
                </p>
            )}
        </>
    );

    return (
        <div
            className={`flex flex-col rounded-2xl border bg-[#fffdf5] p-6 transition ${
                isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
            }`}
        >
            <div className="mb-4 flex h-12 items-center justify-between">
                <span className="text-sm font-medium text-[var(--color-text-secondary)]">발음 분석 결과</span>
                {hasPronunciationResults && <span className="rounded-full bg-[var(--color-success)] px-3 py-1 text-xs font-medium text-white">분석 완료</span>}
                {!hasPronunciationResults && isShowingEvaluationComplete && <span className="rounded-full bg-[var(--color-success)] px-3 py-1 text-xs font-medium text-white">완료</span>}
                {!hasPronunciationResults && !isShowingEvaluationComplete && isEvaluating && <span className="rounded-full bg-[var(--color-brown-300)] px-3 py-1 text-xs font-medium text-white">분석 중</span>}
            </div>

            {!hasPronunciationResults ? (
                <div className="flex flex-col items-center justify-center gap-6 pb-8">{isShowingEvaluationComplete ? renderCompletionState() : renderRecordingReview()}</div>
            ) : (
                <div className="flex flex-1 flex-col space-y-4">
                    <PronunciationResultList
                        results={pronunciationResults}
                        drills={pronunciationDrills}
                        onRetry={onRetryRecording}
                        onSkip={onSkip}
                        recordedAudioUrl={recordedAudioUrl}
                        previousUserPronunciation={retryBookmark?.previousUserPronunciation ?? null}
                        attemptCount={retryBookmark?.attemptCount ?? null}
                    />
                </div>
            )}
        </div>
    );
}

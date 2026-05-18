"use client";

import { useMemo } from "react";
import { Volume2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import type { PlacementSentence } from "@/features/placement/types/placement";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";

interface PlacementStepProps {
    sentence: PlacementSentence;
    stepIndex: number;
    totalSteps: number;
    isEvaluating: boolean;
    evaluationStatusText: string;
    evaluationError: string;
    onListen: () => void;
    onSubmit: (audioBlob: Blob, fileName: string) => Promise<void>;
}

/**
 * P3.15 — placement test 단일 문장 진행 단계.
 *
 * SpeechRecordingPanel 의 흐름 (녹음 → review → 분석) 을 단순화한 것.
 * 분석 결과는 결과 패널에 안 띄우고 다음 단계로 바로 진행한다(진단 흐름이
 * 중간에 음운 결과를 보여 줄 필요 없음 — 최종 결과 화면에서 한 번에 노출).
 *
 * onSubmit 콜백에 audio Blob 을 넘기면 부모(PlacementPageClient)가 발음 분석
 * 파이프라인을 호출하고 결과를 누적한다.
 */
export function PlacementStep({
    sentence,
    stepIndex,
    totalSteps,
    isEvaluating,
    evaluationStatusText,
    evaluationError,
    onListen,
    onSubmit,
}: PlacementStepProps) {
    const {
        recordingState,
        recordedAudioBlob,
        recordedFileLabel,
        recordingElapsedMs,
        recordingError,
        handleRecord,
        handleRetryRecording,
    } = useAudioRecorder();

    const elapsedLabel = useMemo(() => {
        const totalSeconds = Math.max(0, Math.floor(recordingElapsedMs / 1000));
        const minutes = Math.floor(totalSeconds / 60);
        const seconds = totalSeconds % 60;
        return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    }, [recordingElapsedMs]);

    const progressPercent = ((stepIndex + 1) / totalSteps) * 100;

    const handleConfirmAndAnalyze = async () => {
        if (!recordedAudioBlob) return;
        await onSubmit(recordedAudioBlob, recordedFileLabel);
    };

    return (
        <div className="mx-auto flex max-w-2xl flex-col gap-6">
            {/* 진행 표시 — 1/7, 2/7, ... */}
            <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between text-sm text-[var(--color-text-secondary)]">
                    <span>
                        {stepIndex + 1} / {totalSteps}
                    </span>
                    <span className="rounded-full bg-[var(--color-primary-100)] px-2.5 py-0.5 text-xs font-medium text-[var(--color-brown-500)]">
                        진단 진행 중
                    </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-[rgba(122,85,53,0.12)]">
                    <div
                        className="h-full rounded-full bg-[var(--color-brown-300)] transition-[width] duration-500 ease-out"
                        style={{ width: `${progressPercent}%` }}
                    />
                </div>
            </div>

            {/* 문장 카드 */}
            <div className="rounded-3xl border border-[var(--color-border)] bg-white/95 p-6 shadow-[0_16px_36px_rgba(91,58,41,0.08)]">
                <div className="flex items-start justify-between gap-4">
                    <div className="flex-1">
                        <p className="text-xs font-medium uppercase tracking-[0.16em] text-[var(--color-brown-300)]">
                            다음 문장을 읽어 주세요
                        </p>
                        <p className="font-pretendard mt-2 text-2xl leading-relaxed text-[var(--color-text-primary)]">
                            {sentence.text}
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={onListen}
                        aria-label="표준 발음 듣기"
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[var(--color-brown-100)] text-[var(--color-brown-400)] transition hover:bg-[var(--color-brown-200)]"
                    >
                        <Volume2 className="h-5 w-5" />
                    </button>
                </div>
            </div>

            {/* 녹음 영역 */}
            <div className="flex flex-col items-center gap-6 rounded-3xl border border-[var(--color-border)] bg-[#fffdf5] p-6">
                {recordingState === "review" ? (
                    <div className="flex w-full max-w-sm flex-col items-center gap-4">
                        <p className="text-sm text-[var(--color-text-secondary)]">
                            녹음을 마쳤어요. 분석하시려면 확인을 눌러 주세요.
                        </p>
                        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
                            <Button
                                onClick={() => void handleConfirmAndAnalyze()}
                                disabled={isEvaluating}
                                className="bg-[var(--color-success)] text-white hover:bg-[color-mix(in_srgb,var(--color-success)_92%,black)]"
                            >
                                {isEvaluating ? "분석 중..." : "확인하고 다음으로"}
                            </Button>
                            <Button
                                variant="outline"
                                onClick={handleRetryRecording}
                                disabled={isEvaluating}
                                className="border-[var(--color-border)] bg-[#fffdf5]"
                            >
                                다시 녹음
                            </Button>
                        </div>
                    </div>
                ) : (
                    <>
                        <div className="relative w-full max-w-sm">
                            <AudioVisualizer active={recordingState === "recording"} className="max-w-sm" />
                            {recordingState === "recording" && (
                                <div className="pointer-events-none absolute right-4 top-3 rounded-full bg-[rgba(122,85,53,0.08)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-secondary)]">
                                    {elapsedLabel}
                                </div>
                            )}
                        </div>
                        <RecordButton state={recordingState} onClick={handleRecord} size="lg" />
                        <p className="text-sm text-[var(--color-text-secondary)]">
                            {recordingState === "recording"
                                ? "녹음 중..."
                                : evaluationError || recordingError || (isEvaluating ? evaluationStatusText : "버튼을 눌러 녹음을 시작해 보세요.")}
                        </p>
                    </>
                )}
            </div>
        </div>
    );
}

"use client";

import { useMemo } from "react";
import { Volume2, RefreshCw, SkipForward } from "lucide-react";

import { Button } from "@/components/ui/button";
import { AnalysisProgress } from "@/components/analysis-progress";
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
    /**
     * F-Fix: 에러 발생 여부 플래그.
     * true일 때 버튼 영역을 retry/skip 두 버튼으로 교체해 중복 제출을 방지하고
     * 사용자가 명시적으로 다음 행동을 선택하도록 강제한다.
     */
    hasEvaluationError: boolean;
    onListen: () => void;
    onSubmit: (audioBlob: Blob, fileName: string) => Promise<void>;
    /**
     * F-Fix: 에러 후 "다시 시도" 핸들러 — 에러 상태를 초기화하고 같은 단계 유지.
     * 녹음 결과는 그대로 보존되어 사용자가 바로 재분석 요청을 할 수 있다.
     */
    onRetryAfterError: () => void;
    /**
     * F-Fix: 에러 후 "이 문장 건너뛰기" 핸들러 — 현재 단계를 빈 attempt로 기록하고
     * 다음 문장으로 넘어간다. 계속 실패할 때 학습자가 진단을 완료할 수 있게 한다.
     */
    onSkipStep: () => void;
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
 *
 * F-Fix:
 * - hasEvaluationError=true 시 review 영역 버튼을 retry/skip으로 교체
 * - loading(분석 중) 동안 버튼 disabled, 중복 클릭 방지
 * - 에러 후 자동으로 idle 상태로 복귀하지 않음 (부모가 hasEvaluationError를 제어)
 */
export function PlacementStep({
    sentence,
    stepIndex,
    totalSteps,
    isEvaluating,
    evaluationStatusText,
    evaluationError,
    hasEvaluationError,
    onListen,
    onSubmit,
    onRetryAfterError,
    onSkipStep,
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

    // F-Fix: 에러 후 다시 시도 — 부모의 에러 상태를 초기화하고 분석 재요청
    const handleRetryAnalysis = async () => {
        onRetryAfterError();
        if (recordedAudioBlob) {
            await onSubmit(recordedAudioBlob, recordedFileLabel);
        }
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
                        {/* F-Fix: 에러 발생 시 에러 메시지 + retry/skip 버튼 표시 */}
                        {hasEvaluationError ? (
                            <>
                                <div className="w-full rounded-2xl border border-[var(--color-error)]/30 bg-[rgba(220,80,40,0.06)] px-4 py-3">
                                    <p className="text-sm font-semibold text-[var(--color-error)]">
                                        {evaluationError || "발음 분석 중 오류가 발생했어요."}
                                    </p>
                                    <p className="mt-1 text-xs text-[var(--color-text-secondary)]">
                                        다시 시도하거나 이 문장을 건너뛸 수 있어요.
                                    </p>
                                </div>
                                <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
                                    <Button
                                        onClick={() => void handleRetryAnalysis()}
                                        disabled={isEvaluating}
                                        className="bg-[var(--color-success)] text-white hover:bg-[color-mix(in_srgb,var(--color-success)_92%,black)]"
                                    >
                                        <RefreshCw className="mr-1.5 h-4 w-4" />
                                        {isEvaluating ? "재시도 중..." : "다시 시도"}
                                    </Button>
                                    <Button
                                        variant="outline"
                                        onClick={handleRetryRecording}
                                        disabled={isEvaluating}
                                        className="border-[var(--color-border)] bg-[#fffdf5]"
                                    >
                                        다시 녹음
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        onClick={onSkipStep}
                                        disabled={isEvaluating}
                                        className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
                                    >
                                        <SkipForward className="mr-1.5 h-4 w-4" />
                                        이 문장 건너뛰기
                                    </Button>
                                </div>
                            </>
                        ) : (
                            <>
                                <p className="text-sm text-[var(--color-text-secondary)]">
                                    녹음을 마쳤어요. 분석하시려면 확인을 눌러 주세요.
                                </p>
                                {/* 발음 분석 진행 상황 시각화 */}
                                <AnalysisProgress
                                    isActive={isEvaluating}
                                    statusText={evaluationStatusText || undefined}
                                    className="w-full max-w-xs"
                                />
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
                            </>
                        )}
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
                                : recordingError || (isEvaluating ? evaluationStatusText : "버튼을 눌러 녹음을 시작해 보세요.")}
                        </p>
                    </>
                )}
            </div>
        </div>
    );
}

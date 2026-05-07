"use client";

import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { PronunciationResultList } from "@/features/speech/components/speech-pronunciation-result-list";
import { mockPronunciationAnalysis } from "@/features/speech/data/mock-pronunciation-analysis";

interface SpeechRecordingPanelProps {
    hasRecorded: boolean;
    recordingState: "idle" | "recording" | "complete";
    isDragApplied: boolean;
    onRecord: () => void;
}

export function SpeechRecordingPanel({ hasRecorded, recordingState, isDragApplied, onRecord }: SpeechRecordingPanelProps) {
    return (
        <div
            className={`flex flex-col rounded-2xl border bg-[#fffdf5] p-6 transition ${
                isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
            }`}
        >
            <div className="mb-4 flex h-12 items-center justify-between">
                <span className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음 분석 결과</span>
                {hasRecorded && <span className="rounded-full bg-[var(--color-success)] px-3 py-1 text-xs font-medium text-white">분석 완료</span>}
            </div>

            {!hasRecorded ? (
                <div className="flex flex-col items-center justify-center gap-6 pb-8">
                    <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음을 시작하세요</p>
                    <AudioVisualizer active={recordingState === "recording"} className="max-w-sm" />
                    <div className="mt-8">
                        <RecordButton state={recordingState} onClick={onRecord} size="lg" />
                    </div>
                    <p className="mt-8 text-sm text-[var(--color-text-secondary)]">{recordingState === "recording" ? "녹음 중..." : "마이크 버튼을 눌러 시작하세요"}</p>
                </div>
            ) : (
                <div className="flex flex-1 flex-col space-y-4">
                    <PronunciationResultList results={mockPronunciationAnalysis.result} />
                </div>
            )}
        </div>
    );
}

"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, FileAudio, Pause, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { PronunciationResultList } from "@/features/speech/components/speech-pronunciation-result-list";
import { mockPronunciationAnalysis } from "@/features/speech/data/mock-pronunciation-analysis";

interface SpeechRecordingPanelProps {
    hasRecorded: boolean;
    recordingState: "idle" | "recording" | "review" | "complete";
    isDragApplied: boolean;
    recordedAudioUrl: string | null;
    recordedDurationMs: number;
    recordedFileLabel: string;
    recordingElapsedMs: number;
    recordingError: string;
    onRecord: () => void;
    onConfirmRecording: () => void;
    onRetryRecording: () => void;
}

export function SpeechRecordingPanel({
    hasRecorded,
    recordingState,
    isDragApplied,
    recordedAudioUrl,
    recordedDurationMs,
    recordedFileLabel,
    recordingElapsedMs,
    recordingError,
    onRecord,
    onConfirmRecording,
    onRetryRecording,
}: SpeechRecordingPanelProps) {
    const audioRef = useRef<HTMLAudioElement | null>(null);
    const [isPlaying, setIsPlaying] = useState(false);
    const [playbackProgress, setPlaybackProgress] = useState(0);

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
                    {recordingState !== "review" && <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음을 시작하세요</p>}
                    {recordingState === "review" ? (
                        <div className="w-full max-w-sm rounded-2xl border border-[var(--color-border)] bg-white/85 p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.75)]">
                            <div className="mb-4 flex items-center justify-between gap-3">
                                <div className="flex items-center gap-3">
                                    <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[rgba(156,171,111,0.16)] text-[#7a5535]">
                                        <FileAudio className="h-5 w-5" />
                                    </div>
                                    <div>
                                        <p className="text-sm font-semibold text-[var(--color-text-primary)]">녹음 파일이 준비됐어요</p>
                                        <p className="text-xs text-[var(--color-text-secondary)]">방금 녹음한 음성이 저장되었습니다</p>
                                    </div>
                                </div>
                                <span className="inline-flex items-center gap-1 rounded-full bg-[rgba(156,171,111,0.18)] px-2.5 py-1 text-[11px] font-medium text-[#6e7d4b]">
                                    <CheckCircle2 className="h-3.5 w-3.5" />
                                    저장 완료
                                </span>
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
                        <div className="mt-8 flex flex-col items-center gap-3">
                            <p className="text-sm text-[var(--color-text-secondary)]">이 녹음 파일을 사용하시겠습니까?</p>
                            <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
                                <Button onClick={onConfirmRecording} className="bg-[var(--color-success)] text-white hover:bg-[color-mix(in_srgb,var(--color-success)_92%,black)]">
                                    예
                                </Button>
                                <Button variant="outline" onClick={onRetryRecording} className="border-[var(--color-border)] bg-[#fffdf5]">
                                    다시 녹음하기
                                </Button>
                            </div>
                        </div>
                    ) : (
                        <p className="mt-8 text-sm text-[var(--color-text-secondary)]">{recordingState === "recording" ? "녹음 중..." : recordingError || "마이크 버튼을 눌러 시작하세요"}</p>
                    )}
                </div>
            ) : (
                <div className="flex flex-1 flex-col space-y-4">
                    <PronunciationResultList results={mockPronunciationAnalysis.result} />
                </div>
            )}
        </div>
    );
}

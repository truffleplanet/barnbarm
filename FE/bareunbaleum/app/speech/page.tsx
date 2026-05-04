"use client";

import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/shared/header";
import { SearchInput } from "@/features/speech/components/search-input";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";
import { mockPronunciationAnalysis } from "@/features/speech/data/mock-pronunciation-analysis";
import { PronunciationResultList } from "@/features/speech/components/pronunciation-result-list";
import { analyzeSpeech, correctSpeechScript } from "@/features/speech/api/search-api";
import { Button } from "@/components/ui/button";
import { ArrowUp, ArrowLeft, X } from "lucide-react";

type ViewState = "search" | "result" | "recording";

export default function SearchPage() {
    const [view, setView] = useState<ViewState>("search");
    const [currentText, setCurrentText] = useState("");
    const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle");
    const [hasRecorded, setHasRecorded] = useState(false);
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);

    useEffect(() => {
        if (!isDragApplied) return;

        const timer = setTimeout(() => {
            setIsDragApplied(false);
        }, 1000);

        return () => clearTimeout(timer);
    }, [isDragApplied]);

    const handleSearch = async (text: string) => {
        setIsSearching(true);
        setSearchError("");

        try {
            const response = await correctSpeechScript({
                inputText: text,
            });
            setCurrentText(response.result.processed);
            setView("result");
            setDragSelectedText("");
            setIsDragApplied(false);
        } catch (error) {
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "검색 중 오류가 발생했습니다.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleRecord = () => {
        if (recordingState === "idle") {
            setRecordingState("recording");
        } else if (recordingState === "recording") {
            setRecordingState("complete");
            setHasRecorded(true);
        } else {
            setRecordingState("idle");
        }
    };

    const handleBack = () => {
        setView("search");
        setCurrentText("");
        setRecordingState("idle");
        setHasRecorded(false);
        setDragSelectedText("");
        setIsDragApplied(false);
        setSearchError("");
    };

    const searchToDrag = async (text: string) => {
        const trimmedText = text.trim();

        if (!trimmedText) return;

        setIsSearching(true);
        setSearchError("");

        try {
            const response = await analyzeSpeech({
                inputText: trimmedText,
            });

            setCurrentText(response.result.processed);
            setRecordingState("idle");
            setHasRecorded(false);
            setDragSelectedText("");
            setIsDragApplied(true);
        } catch (error) {
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "검색 중 오류가 발생했습니다.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleTextSelect = () => {
        const selection = window.getSelection();

        if (!selection || selection.rangeCount === 0) {
            setDragSelectedText("");
            return;
        }

        const selectedText = selection.toString().trim();
        if (!selectedText) {
            setDragSelectedText("");
            return;
        }

        const range = selection.getRangeAt(0);
        const container = searchTextRef.current;

        if (!container || !container.contains(range.commonAncestorContainer)) {
            setDragSelectedText("");
            return;
        }

        setDragSelectedText(selectedText);
    };

    const clearSelectedText = () => {
        setDragSelectedText("");
        window.getSelection()?.removeAllRanges();
    };

    const handleGuideListen = () => {
        const textToSpeak = currentText.trim();
        if (!textToSpeak || typeof window === "undefined" || !("speechSynthesis" in window)) return;

        const utterance = new SpeechSynthesisUtterance(textToSpeak);
        utterance.lang = "ko-KR";

        const koVoice = window.speechSynthesis.getVoices().find((voice) => voice.lang.toLowerCase().startsWith("ko"));
        if (koVoice) utterance.voice = koVoice;

        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-4xl px-4 py-8">
                {view === "search" && (
                    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-8">
                        <h1 className="text-center text-2xl font-bold text-[var(--color-text-primary)] text-balance">오늘은 어떤 발음을 공부해 볼까요~?</h1>
                        <SearchInput onSubmit={handleSearch} />
                        {isSearching && <p className="text-sm text-[var(--color-text-secondary)]">교정 중...</p>}
                        {searchError && <p className="text-sm font-medium text-[var(--color-error)]">{searchError}</p>}
                    </div>
                )}

                {view === "result" && (
                    <div className="space-y-6">
                        <div className="flex items-center gap-4">
                            <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                                <ArrowLeft className="h-5 w-5" />
                            </Button>
                            <span className="text-sm text-[var(--color-text-secondary)]">검색 (입력되거나 내 발음 분석 가능)</span>
                        </div>

                        <div className="space-y-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
                            <p
                                ref={searchTextRef}
                                onMouseUp={handleTextSelect}
                                onTouchEnd={handleTextSelect}
                                className="font-pretendard select-text text-xl font-bold text-[var(--color-text-primary)] selection:bg-[var(--color-primary-300)] selection:text-[var(--color-brown-500)]"
                            >
                                {currentText}
                            </p>

                            <div className="space-y-3 rounded-xl bg-gradient-to-r from-[#f8fbf2] to-[#eef5df] p-3 shadow-[0_6px_20px_rgba(154,170,120,0.18)]">
                                <div className="flex items-center justify-between gap-3">
                                    <span className="inline-flex items-center rounded-full bg-[#9cab6f] px-2.5 py-1 text-xs font-semibold text-white">
                                        {dragSelectedText ? "선택 중" : "선택 없음"}
                                    </span>
                                    <span className="inline-flex h-8 items-center px-2.5 text-xs font-semibold text-[#5f6f46]">
                                        {dragSelectedText ? `${dragSelectedText.length}자 선택됨` : "0자 선택됨"}
                                    </span>
                                </div>

                                <div
                                    className={`font-pretendard min-h-12 rounded-lg bg-white px-3 py-2 text-lg font-bold text-[#4f5f38] ${
                                        dragSelectedText ? "border-2 border-dashed border-[#9cab6f]" : "border border-[#d7e2bf]"
                                    }`}
                                >
                                    <p>{dragSelectedText ? dragSelectedText : "문장에서 원하는 부분을 드래그해서 선택해 보세요."}</p>

                                    <div className="mt-3 flex items-center justify-end gap-2">
                                        {dragSelectedText && (
                                            <Button
                                                type="button"
                                                variant="ghost"
                                                size="icon-sm"
                                                onClick={clearSelectedText}
                                                aria-label="선택 텍스트 지우기"
                                                title="선택 텍스트 지우기"
                                                className="text-[#6c7d50] hover:bg-[#eef5df] hover:text-[#4f5f38]"
                                            >
                                                <X className="h-4 w-4" />
                                            </Button>
                                        )}
                                        <Button
                                            type="button"
                                            size="icon-sm"
                                            onClick={() => searchToDrag(dragSelectedText)}
                                            disabled={!dragSelectedText}
                                            className={`shadow-md transition ${
                                                dragSelectedText ? "bg-[#879a5f] text-white ring-2 ring-[#dfe8ca] motion-safe:animate-pulse hover:bg-[#73874f]" : "bg-[#cddbb0] text-white"
                                            } disabled:opacity-60`}
                                        >
                                            <ArrowUp className="h-4 w-4" />
                                        </Button>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                            <div
                                className={`flex flex-col rounded-2xl border bg-[var(--color-primary-100)] p-6 transition ${
                                    isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
                                }`}
                            >
                                <div className="mb-4 flex h-12 items-center justify-between">
                                    <span className="text-sm font-medium text-[var(--color-text-secondary)]">표준 발음 가이드</span>

                                    <div className="flex items-center gap-1 rounded-full border border-[var(--color-border)] bg-[var(--color-surface)] p-1">
                                        <Button
                                            type="button"
                                            variant="ghost"
                                            size="sm"
                                            onClick={handleGuideListen}
                                            className="h-8 rounded-full px-3 text-[var(--color-brown-400)] hover:text-[var(--color-brown-500)]"
                                        >
                                            가이드 듣기
                                        </Button>
                                        <SpeakerButton onClick={handleGuideListen} />
                                    </div>
                                </div>

                                <div className="flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
                                    <h2 className="mb-6 font-pretendard text-2xl font-bold text-[var(--color-text-primary)]">{currentText}</h2>
                                </div>
                            </div>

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
                                        <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음 시작</p>
                                        <AudioVisualizer active={recordingState === "recording"} className="max-w-sm" />
                                        <div className="mt-8">
                                            <RecordButton state={recordingState} onClick={handleRecord} size="lg" />
                                        </div>
                                        <p className="mt-8 text-sm text-[var(--color-text-secondary)]">{recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 시작하세요"}</p>
                                    </div>
                                ) : (
                                    <div className="flex flex-1 flex-col space-y-4">
                                        <PronunciationResultList results={mockPronunciationAnalysis.result} />
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>
                )}
            </main>
        </div>
    );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/shared/header";
import { SearchInput } from "@/features/speech/components/search-input";
import { Mascot } from "@/components/shared/mascot";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";
import { AnalysisResult } from "@/features/speech/components/analysis-result";
import { Button } from "@/components/ui/button";
import { ArrowUp, ArrowLeft, Save, X } from "lucide-react";

type ViewState = "search" | "result" | "recording";

export default function SearchPage() {
    const [view, setView] = useState<ViewState>("search");
    const [originalText, setOriginalText] = useState("");
    const [currentText, setCurrentText] = useState("");
    const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle");
    const [hasRecorded, setHasRecorded] = useState(false);
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);

    useEffect(() => {
        if (!isDragApplied) return;

        const timer = setTimeout(() => {
            setIsDragApplied(false);
        }, 1000);

        return () => clearTimeout(timer);
    }, [isDragApplied]);

    const handleSearch = (text: string) => {
        setOriginalText(text);
        setCurrentText(text);
        setView("result");
        setDragSelectedText("");
        setIsDragApplied(false);
    };

    const handleRecord = () => {
        if (recordingState === "idle") {
            setRecordingState("recording");
            // Simulate recording for 2 seconds
            setTimeout(() => {
                setRecordingState("complete");
                setHasRecorded(true);
            }, 2000);
        } else if (recordingState === "recording") {
            setRecordingState("complete");
            setHasRecorded(true);
        } else {
            setRecordingState("idle");
        }
    };

    const handleBack = () => {
        setView("search");
        setOriginalText("");
        setCurrentText("");
        setRecordingState("idle");
        setHasRecorded(false);
        setDragSelectedText("");
        setIsDragApplied(false);
    };

    const searchToDrag = (text: string) => {
        const trimmedText = text.trim();

        if (!trimmedText) return;

        setCurrentText(trimmedText);
        setRecordingState("idle");
        setHasRecorded(false);
        setDragSelectedText("");
        setIsDragApplied(true);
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

    // 추후 ai로 교체 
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
                    <div className="flex flex-col items-center justify-center min-h-[60vh] gap-8">
                        <h1 className="text-2xl font-bold text-[var(--color-text-primary)] text-center text-balance">오늘은 어떤 발음을 공부해 볼까요~?</h1>
                        <SearchInput onSubmit={handleSearch} />
                    </div>
                )}

                {view === "result" && (
                    <div className="space-y-6">
                        {/* Back button and input display */}
                        <div className="flex items-center gap-4">
                            <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                                <ArrowLeft className="h-5 w-5" />
                            </Button>
                            <span className="text-sm text-[var(--color-text-secondary)]">검색 (입력되거나 내 발음 분석 가능)</span>
                        </div>

                        {/* Original text card */}
                        <div className="p-5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] space-y-4">
                            <p
                                ref={searchTextRef}
                                onMouseUp={handleTextSelect}
                                onTouchEnd={handleTextSelect}
                                className="text-xl font-bold text-[var(--color-text-primary)] font-pretendard select-text selection:bg-[var(--color-primary-300)] selection:text-[var(--color-brown-500)]"
                            >
                                {originalText}
                            </p>

                            <div className="rounded-xl bg-gradient-to-r from-[#f8fbf2] to-[#eef5df] p-3 space-y-3 shadow-[0_6px_20px_rgba(154,170,120,0.18)]">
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
                                                className="text-[#6c7d50] hover:text-[#4f5f38] hover:bg-[#eef5df]"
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
                                                dragSelectedText ? "bg-[#879a5f] hover:bg-[#73874f] text-white ring-2 ring-[#dfe8ca] motion-safe:animate-pulse" : "bg-[#cddbb0] text-white"
                                            } disabled:opacity-60`}
                                        >
                                            <ArrowUp className="h-4 w-4" />
                                        </Button>
                                    </div>
                                </div>
                            </div>
                        </div>

                        {/* Two column layout */}
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                            {/* Left: Standard pronunciation */}
                            <div
                                className={`rounded-2xl border bg-[var(--color-primary-100)] p-6 flex flex-col transition ${
                                    isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
                                }`}
                            >
                                <div className="flex items-center justify-between mb-4">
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

                                <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 flex-1 flex flex-col justify-between">
                                    <h2 className="text-2xl font-bold text-[var(--color-text-primary)] mb-6 font-pretendard">{currentText}</h2>
                                </div>
                            </div>
                            {/* Right: Recording section */}
                            <div
                                className={`rounded-2xl border bg-[var(--color-surface)] p-6 transition ${
                                    isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
                                }`}
                            >
                                <div className="flex items-center justify-between mb-4">
                                    <span className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음 분석 결과</span>
                                </div>

                                {!hasRecorded ? (
                                    <div className="flex flex-col items-center justify-center py-8 gap-6">
                                        <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음 시작</p>
                                        <RecordButton state={recordingState} onClick={handleRecord} size="lg" />
                                        <p className="text-sm text-[var(--color-text-secondary)]">{recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 시작하세요"}</p>
                                    </div>
                                ) : (
                                    <div className="space-y-4">
                                        <div className="flex items-center justify-between mb-2">
                                            <span className="text-sm font-medium text-[var(--color-text-secondary)]">표준 발음 가이드</span>
                                            <span className="px-3 py-1 text-xs font-medium rounded-full bg-[var(--color-success)] text-white">분석 완료</span>
                                        </div>

                                        <Mascot mood="encouraging" size="md" className="mx-auto" />

                                        <AnalysisResult
                                            title="내 발음"
                                            originalText={currentText}
                                            highlightedParts={[{ text: "마" }, { text: "딛", isError: true }, { text: "는 바" }, { text: "볼", isError: false }, { text: " 머걷따" }]}
                                            corrections={[
                                                {
                                                    original: "맛있는역",
                                                    corrected: "마신는",
                                                    explanation: "발침은 표준 발음법에 따라 [ㄴ, ㅁ]으로 소리 나는 비음화가 발화됩니다. 마신는으로 연습해 보세요!",
                                                },
                                            ]}
                                        />

                                        <Button className="w-full bg-[var(--color-primary-400)] hover:bg-[var(--color-primary-500)] text-[var(--color-brown-500)]">
                                            <Save className="h-4 w-4 mr-2" />
                                            분석 결과 저장하기
                                        </Button>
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

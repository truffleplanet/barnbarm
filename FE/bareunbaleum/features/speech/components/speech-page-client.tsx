"use client";

import { useEffect, useRef, useState } from "react";

import { Header } from "@/components/shared/header";
import { analyzeSpeech, correctSpeechScript } from "@/features/speech/api/search-api";
import { SpeechResultView } from "@/features/speech/components/speech-result-view";
import { SpeechSearchView } from "@/features/speech/components/speech-search-view";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";

type ViewState = "search" | "result" | "recording";

export default function SpeechPageClient() {
    const [view, setView] = useState<ViewState>("search");
    const [currentText, setCurrentText] = useState("");
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);
    const {
        hasRecorded,
        recordedAudioUrl,
        recordedDurationMs,
        recordedFileLabel,
        recordingElapsedMs,
        recordingError,
        recordingState,
        handleConfirmRecording,
        handleRecord,
        handleRetryRecording,
        resetRecorder,
    } = useAudioRecorder();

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

    const handleBack = () => {
        resetRecorder();
        setView("search");
        setCurrentText("");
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

            resetRecorder();
            setCurrentText(response.result.processed);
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
                {view === "search" && <SpeechSearchView isSearching={isSearching} searchError={searchError} onSearch={handleSearch} />}

                {view === "result" && (
                    <SpeechResultView
                        currentText={currentText}
                        dragSelectedText={dragSelectedText}
                        hasRecorded={hasRecorded}
                        isDragApplied={isDragApplied}
                        recordingState={recordingState}
                        recordedAudioUrl={recordedAudioUrl}
                        recordedDurationMs={recordedDurationMs}
                        recordedFileLabel={recordedFileLabel}
                        recordingElapsedMs={recordingElapsedMs}
                        recordingError={recordingError}
                        searchTextRef={searchTextRef}
                        onBack={handleBack}
                        onTextSelect={handleTextSelect}
                        onClearSelectedText={clearSelectedText}
                        onAnalyzeSelectedText={() => searchToDrag(dragSelectedText)}
                        onGuideListen={handleGuideListen}
                        onRecord={handleRecord}
                        onConfirmRecording={handleConfirmRecording}
                        onRetryRecording={handleRetryRecording}
                    />
                )}
            </main>
        </div>
    );
}

"use client";

import { useEffect, useRef, useState } from "react";

import { Header } from "@/components/shared/header";
import { analyzeSpeech, correctSpeechScript, pollSpeechRecord, requestSpeechRecord } from "@/features/speech/api/search-api";
import { SpeechResultView } from "@/features/speech/components/speech-result-view";
import { SpeechSearchView } from "@/features/speech/components/speech-search-view";
import type { PronunciationResultItem, SpeechRecordCompletedResult } from "@/features/speech/types/pronunciation-result";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";

type ViewState = "search" | "result" | "recording";

export default function SpeechPageClient() {
    const [view, setView] = useState<ViewState>("search");
    const [currentText, setCurrentText] = useState("");
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [pronunciationResults, setPronunciationResults] = useState<PronunciationResultItem[]>([]);
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);
    const {
        hasRecorded,
        recordedAudioBlob,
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

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "음성을 텍스트로 변환하고 있어요...";
        if (status === "EVALUATING") return "발음을 평가하고 있어요...";
        return "발음 평가를 준비하고 있어요...";
    };

    const buildPronunciationResults = (result: SpeechRecordCompletedResult): PronunciationResultItem[] => {
        const feedback = result.isCorrect || !result.content
            ? []
            : [
                  {
                      type: result.type ?? "피드백",
                      content: result.content,
                  },
              ];

        return [
            {
                original: result.original,
                standardPronunciation: result.standardPronunciation,
                userPronunciation: result.userPronunciation,
                isCorrect: result.isCorrect,
                feedback,
            },
        ];
    };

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
        setEvaluationError("");
        setEvaluationStatusText("");
        setPronunciationResults([]);
        setIsEvaluating(false);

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
        setIsEvaluating(false);
        setEvaluationStatusText("");
        setEvaluationError("");
        setPronunciationResults([]);
    };

    const searchToDrag = async (text: string) => {
        const trimmedText = text.trim();

        if (!trimmedText) return;

        setIsSearching(true);
        setSearchError("");
        setEvaluationError("");
        setEvaluationStatusText("");
        setPronunciationResults([]);
        setIsEvaluating(false);

        try {
            const response = await analyzeSpeech({
                inputText: trimmedText,
            });

            resetRecorder();
            setCurrentText(trimmedText);
            setPronunciationResults(response.result);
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

    const handleRetryAndResetEvaluation = () => {
        handleRetryRecording();
        setEvaluationError("");
        setEvaluationStatusText("");
        setPronunciationResults([]);
        setIsEvaluating(false);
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

    const handleConfirmAndEvaluateRecording = async () => {
        if (!recordedAudioBlob) {
            setEvaluationError("업로드할 녹음 파일을 찾을 수 없습니다. 다시 녹음해주세요.");
            return;
        }

        const textToEvaluate = currentText.trim();
        if (!textToEvaluate) {
            setEvaluationError("평가할 문장이 없습니다.");
            return;
        }

        setIsEvaluating(true);
        setEvaluationError("");
        setEvaluationStatusText("발음 평가를 요청하고 있어요...");
        setPronunciationResults([]);

        try {
            const requestResponse = await requestSpeechRecord(textToEvaluate, recordedAudioBlob, recordedFileLabel);
            setEvaluationStatusText("발음 평가를 준비하고 있어요...");

            const finalResult = await pollSpeechRecord(requestResponse.result.jobId, {
                onProgress: (status) => {
                    setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });
            setPronunciationResults(buildPronunciationResults(finalResult));
            setEvaluationStatusText("발음 평가가 완료됐어요.");
            handleConfirmRecording();
        } catch (error) {
            const normalizedError = error as { message?: string };
            setEvaluationError(normalizedError.message ?? "발음 평가 중 오류가 발생했습니다.");
        } finally {
            setIsEvaluating(false);
        }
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
                        isEvaluating={isEvaluating}
                        evaluationStatusText={evaluationStatusText}
                        evaluationError={evaluationError}
                        pronunciationResults={pronunciationResults}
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
                        onConfirmRecording={() => void handleConfirmAndEvaluateRecording()}
                        onRetryRecording={handleRetryAndResetEvaluation}
                    />
                )}
            </main>
        </div>
    );
}

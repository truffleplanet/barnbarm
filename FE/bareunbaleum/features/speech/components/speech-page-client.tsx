"use client";

import { useEffect, useRef, useState } from "react";

import { Header } from "@/components/shared/header";
import { analyzeSpeech, correctSpeechScript, pollSpeechRecord, requestSpeechRecord } from "@/features/speech/api/search-api";
import { SpeechResultView } from "@/features/speech/components/speech-result-view";
import { SpeechSearchView } from "@/features/speech/components/speech-search-view";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { useTTS } from "@/lib/tts/provider";
import { reportError } from "@/lib/reporter";

type ViewState = "search" | "result" | "recording";

const FEEDBACK_TRANSITION_DELAY_MS = 2200;

export default function SpeechPageClient() {
    const tts = useTTS();
    const [view, setView] = useState<ViewState>("search");
    const [currentText, setCurrentText] = useState("");
    const [pronunciationText, setPronunciationText] = useState("");
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [isShowingEvaluationComplete, setIsShowingEvaluationComplete] = useState(false);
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
        if (status === "TRANSCRIBING") return "녹음 내용을 텍스트로 변환하고 있어요.";
        if (status === "EVALUATING") return "발음 결과를 분석하고 있어요.";
        return "발음 분석 결과를 불러오고 있어요.";
    };

    useEffect(() => {
        if (!isDragApplied) return;

        const timer = setTimeout(() => {
            setIsDragApplied(false);
        }, 1000);

        return () => clearTimeout(timer);
    }, [isDragApplied]);

    const resetEvaluationState = () => {
        setEvaluationError("");
        setEvaluationStatusText("");
        setPronunciationResults([]);
        setIsEvaluating(false);
        setIsShowingEvaluationComplete(false);
    };

    const normalizeAnalyzeResult = (result: unknown, fallbackText: string) => {
        if (Array.isArray(result)) {
            return {
                items: result as PronunciationResultItem[],
                pronunciation: result.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
            };
        }

        if (typeof result === "object" && result !== null) {
            const candidate = result as {
                pronunciation?: string;
                items?: PronunciationResultItem[];
                results?: PronunciationResultItem[];
                standardPronunciation?: string;
                userPronunciation?: string;
                feedback?: PronunciationResultItem["feedback"];
                isCorrect?: boolean;
            };

            if (Array.isArray(candidate.items)) {
                return {
                    items: candidate.items,
                    pronunciation: candidate.pronunciation ?? candidate.items.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                };
            }

            if (Array.isArray(candidate.results)) {
                return {
                    items: candidate.results,
                    pronunciation: candidate.pronunciation ?? candidate.results.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                };
            }

            if (candidate.userPronunciation && candidate.standardPronunciation) {
                return {
                    items: [
                        {
                            original: fallbackText,
                            userPronunciation: candidate.userPronunciation,
                            standardPronunciation: candidate.standardPronunciation,
                            isCorrect: candidate.isCorrect ?? false,
                            feedback: candidate.feedback ?? [],
                        },
                    ],
                    pronunciation: candidate.pronunciation ?? candidate.standardPronunciation,
                };
            }

            if (typeof candidate.pronunciation === "string") {
                return {
                    items: [],
                    pronunciation: candidate.pronunciation,
                };
            }
        }

        return {
            items: [],
            pronunciation: "",
        };
    };

    const loadPronunciationForText = async (text: string) => {
        const scriptResponse = await correctSpeechScript({
            inputText: text,
        });
        const processedText = scriptResponse.result.processed;

        const analyzeResponse = await analyzeSpeech({
            inputText: processedText,
        });
        const normalized = normalizeAnalyzeResult(analyzeResponse.result, processedText);

        return {
            processedText,
            pronunciation: normalized.pronunciation,
            results: normalized.items,
        };
    };

    const handleSearch = async (text: string) => {
        setIsSearching(true);
        setSearchError("");
        resetEvaluationState();

        try {
            const response = await loadPronunciationForText(text);
            setCurrentText(response.processedText);
            setPronunciationText(response.pronunciation);
            setView("result");
            setDragSelectedText("");
            setIsDragApplied(false);
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "correct" });
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "문장을 불러오는 중 오류가 발생했어요.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleBack = () => {
        resetRecorder();
        setView("search");
        setCurrentText("");
        setPronunciationText("");
        setDragSelectedText("");
        setIsDragApplied(false);
        setSearchError("");
        resetEvaluationState();
    };

    const searchToDrag = async (text: string) => {
        const trimmedText = text.trim();

        if (!trimmedText) return;

        setIsSearching(true);
        setSearchError("");
        resetEvaluationState();

        try {
            const response = await loadPronunciationForText(trimmedText);

            resetRecorder();
            setCurrentText(response.processedText);
            setPronunciationText(response.pronunciation);
            setPronunciationResults(response.results);
            setDragSelectedText("");
            setIsDragApplied(true);
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "analyze" });
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "문장을 분석하는 중 오류가 발생했어요.");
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
        resetEvaluationState();
    };

    const handleGuideListen = () => {
        void tts.speak(currentText);
    };

    const handleConfirmAndEvaluateRecording = async () => {
        if (!recordedAudioBlob) {
            setEvaluationError("녹음 파일을 찾을 수 없어요. 다시 녹음해 주세요.");
            return;
        }

        const textToEvaluate = currentText.trim();
        if (!textToEvaluate) {
            setEvaluationError("분석할 문장이 없어요.");
            return;
        }

        setIsEvaluating(true);
        setIsShowingEvaluationComplete(false);
        setEvaluationError("");
        setEvaluationStatusText("발음 분석을 요청하고 있어요.");
        setPronunciationResults([]);

        try {
            const requestResponse = await requestSpeechRecord(textToEvaluate, recordedAudioBlob, recordedFileLabel);
            setEvaluationStatusText("발음 분석 결과를 불러오고 있어요.");

            const finalResult = await pollSpeechRecord(requestResponse.result.jobId, {
                onProgress: (status: string) => {
                    setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });

            setEvaluationStatusText("분석이 완료되었습니다.");
            setIsShowingEvaluationComplete(true);
            await new Promise((resolve) => window.setTimeout(resolve, FEEDBACK_TRANSITION_DELAY_MS));

            handleConfirmRecording();
            setPronunciationResults(finalResult);
            setIsShowingEvaluationComplete(false);
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "poll" });
            const normalizedError = error as { message?: string };
            setEvaluationError(normalizedError.message ?? "발음 분석 중 오류가 발생했어요.");
            setIsShowingEvaluationComplete(false);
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
                        pronunciationText={pronunciationText}
                        dragSelectedText={dragSelectedText}
                        hasRecorded={hasRecorded}
                        isDragApplied={isDragApplied}
                        isEvaluating={isEvaluating}
                        isShowingEvaluationComplete={isShowingEvaluationComplete}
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

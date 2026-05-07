"use client";

import { useEffect, useRef, useState } from "react";

import { Header } from "@/components/shared/header";
import { analyzeSpeech, correctSpeechScript } from "@/features/speech/api/search-api";
import { SpeechResultView } from "@/features/speech/components/speech-result-view";
import { SpeechSearchView } from "@/features/speech/components/speech-search-view";

type ViewState = "search" | "result" | "recording";

export default function SpeechPageClient() {
    const [view, setView] = useState<ViewState>("search");
    const [currentText, setCurrentText] = useState("");
    const [recordingState, setRecordingState] = useState<"idle" | "recording" | "review" | "complete">("idle");
    const [hasRecorded, setHasRecorded] = useState(false);
    const [recordedAudioUrl, setRecordedAudioUrl] = useState<string | null>(null);
    const [recordedDurationMs, setRecordedDurationMs] = useState(0);
    const [recordedFileLabel, setRecordedFileLabel] = useState("recording.webm");
    const [recordingError, setRecordingError] = useState("");
    const [recordingElapsedMs, setRecordingElapsedMs] = useState(0);
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);
    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const mediaStreamRef = useRef<MediaStream | null>(null);
    const recordedChunksRef = useRef<Blob[]>([]);
    const recordingStartedAtRef = useRef<number | null>(null);

    useEffect(() => {
        if (!isDragApplied) return;

        const timer = setTimeout(() => {
            setIsDragApplied(false);
        }, 1000);

        return () => clearTimeout(timer);
    }, [isDragApplied]);

    useEffect(() => {
        return () => {
            if (recordedAudioUrl) {
                URL.revokeObjectURL(recordedAudioUrl);
            }
            mediaRecorderRef.current?.stream.getTracks().forEach((track) => track.stop());
            mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
        };
    }, [recordedAudioUrl]);

    useEffect(() => {
        if (recordingState !== "recording") return;

        const interval = window.setInterval(() => {
            if (!recordingStartedAtRef.current) return;
            setRecordingElapsedMs(Math.max(0, Math.round(window.performance.now() - recordingStartedAtRef.current)));
        }, 200);

        return () => window.clearInterval(interval);
    }, [recordingState]);

    const resetRecordedAudio = () => {
        if (recordedAudioUrl) {
            URL.revokeObjectURL(recordedAudioUrl);
        }
        setRecordedAudioUrl(null);
        setRecordedDurationMs(0);
        setRecordedFileLabel("recording.webm");
        setRecordingElapsedMs(0);
        recordedChunksRef.current = [];
    };

    const getSupportedMimeType = () => {
        if (typeof MediaRecorder === "undefined") return "";

        const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
        return candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
    };

    const getFileExtension = (mimeType: string) => {
        if (mimeType.includes("ogg")) return "ogg";
        if (mimeType.includes("mp4")) return "m4a";
        return "webm";
    };

    const discardActiveRecording = () => {
        const recorder = mediaRecorderRef.current;

        if (recorder && recorder.state !== "inactive") {
            recorder.ondataavailable = null;
            recorder.onstop = null;
            recorder.onerror = null;
            recorder.stop();
        }

        mediaRecorderRef.current = null;
        mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
        mediaStreamRef.current = null;
        recordingStartedAtRef.current = null;
        setRecordingElapsedMs(0);
        recordedChunksRef.current = [];
    };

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

    const handleRecord = async () => {
        if (recordingState === "idle") {
            if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia) {
                setRecordingError("이 브라우저에서는 녹음을 지원하지 않습니다.");
                return;
            }

            try {
                resetRecordedAudio();
                setRecordingError("");

                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                const mimeType = getSupportedMimeType();
                const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);

                mediaStreamRef.current = stream;
                mediaRecorderRef.current = recorder;
                recordedChunksRef.current = [];
                recordingStartedAtRef.current = window.performance.now();
                setRecordingElapsedMs(0);

                recorder.ondataavailable = (event) => {
                    if (event.data.size > 0) {
                        recordedChunksRef.current.push(event.data);
                    }
                };

                recorder.onstop = () => {
                    const duration = recordingStartedAtRef.current ? Math.max(0, Math.round(window.performance.now() - recordingStartedAtRef.current)) : 0;
                    const outputMimeType = recorder.mimeType || mimeType || "audio/webm";
                    if (recordedChunksRef.current.length === 0) {
                        setRecordingError("녹음된 음성을 찾지 못했습니다. 다시 시도해 주세요.");
                        setRecordingState("idle");
                        stream.getTracks().forEach((track) => track.stop());
                        mediaStreamRef.current = null;
                        mediaRecorderRef.current = null;
                        recordingStartedAtRef.current = null;
                        setRecordingElapsedMs(0);
                        return;
                    }
                    const audioBlob = new Blob(recordedChunksRef.current, { type: outputMimeType });
                    const nextAudioUrl = URL.createObjectURL(audioBlob);

                    setRecordedAudioUrl(nextAudioUrl);
                    setRecordedDurationMs(duration);
                    setRecordedFileLabel(`recording_${new Date().getTime()}.${getFileExtension(outputMimeType)}`);
                    setRecordingState("review");

                    stream.getTracks().forEach((track) => track.stop());
                    mediaStreamRef.current = null;
                    mediaRecorderRef.current = null;
                    recordingStartedAtRef.current = null;
                    setRecordingElapsedMs(0);
                };

                recorder.onerror = () => {
                    setRecordingError("녹음 중 문제가 발생했습니다. 다시 시도해 주세요.");
                    stream.getTracks().forEach((track) => track.stop());
                    mediaStreamRef.current = null;
                    mediaRecorderRef.current = null;
                    recordingStartedAtRef.current = null;
                    setRecordingElapsedMs(0);
                    setRecordingState("idle");
                };

                recorder.start();
                setRecordingState("recording");
            } catch {
                setRecordingError("마이크 권한을 확인한 뒤 다시 시도해 주세요.");
                setRecordingState("idle");
            }
            return;
        }

        if (recordingState === "recording") {
            mediaRecorderRef.current?.stop();
        }
    };

    const handleConfirmRecording = () => {
        setRecordingState("complete");
        setHasRecorded(true);
    };

    const handleRetryRecording = () => {
        discardActiveRecording();
        resetRecordedAudio();
        setRecordingError("");
        setRecordingState("idle");
        setHasRecorded(false);
    };

    const handleBack = () => {
        discardActiveRecording();
        setView("search");
        setCurrentText("");
        setRecordingState("idle");
        setHasRecorded(false);
        resetRecordedAudio();
        setRecordingError("");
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

            discardActiveRecording();
            setCurrentText(response.result.processed);
            setRecordingState("idle");
            setHasRecorded(false);
            resetRecordedAudio();
            setRecordingError("");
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

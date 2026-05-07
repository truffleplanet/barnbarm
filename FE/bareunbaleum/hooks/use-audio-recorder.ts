"use client";

import { useEffect, useRef, useState } from "react";

export type AudioRecordingState = "idle" | "recording" | "review" | "complete";

export function useAudioRecorder() {
    const [recordingState, setRecordingState] = useState<AudioRecordingState>("idle");
    const [hasRecorded, setHasRecorded] = useState(false);
    const [recordedAudioUrl, setRecordedAudioUrl] = useState<string | null>(null);
    const [recordedDurationMs, setRecordedDurationMs] = useState(0);
    const [recordedFileLabel, setRecordedFileLabel] = useState("recording.webm");
    const [recordingError, setRecordingError] = useState("");
    const [recordingElapsedMs, setRecordingElapsedMs] = useState(0);

    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const mediaStreamRef = useRef<MediaStream | null>(null);
    const recordedChunksRef = useRef<Blob[]>([]);
    const recordingStartedAtRef = useRef<number | null>(null);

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

    const resetRecorder = () => {
        discardActiveRecording();
        resetRecordedAudio();
        setRecordingError("");
        setRecordingState("idle");
        setHasRecorded(false);
    };

    return {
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
    };
}

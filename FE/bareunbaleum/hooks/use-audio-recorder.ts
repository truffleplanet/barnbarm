"use client";

import { useEffect, useRef, useState } from "react";
import { reportError } from "@/lib/reporter";

export type AudioRecordingState = "idle" | "recording" | "review" | "complete";

export function useAudioRecorder() {
    const [recordingState, setRecordingState] = useState<AudioRecordingState>("idle");
    const [hasRecorded, setHasRecorded] = useState(false);
    const [recordedAudioBlob, setRecordedAudioBlob] = useState<Blob | null>(null);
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
        setRecordedAudioBlob(null);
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

    const encodeWav = (audioBuffer: AudioBuffer) => {
        const numberOfChannels = audioBuffer.numberOfChannels;
        const sampleRate = audioBuffer.sampleRate;
        const format = 1;
        const bitDepth = 16;
        const bytesPerSample = bitDepth / 8;
        const blockAlign = numberOfChannels * bytesPerSample;
        const dataLength = audioBuffer.length * blockAlign;
        const buffer = new ArrayBuffer(44 + dataLength);
        const view = new DataView(buffer);

        const writeString = (offset: number, value: string) => {
            for (let i = 0; i < value.length; i += 1) {
                view.setUint8(offset + i, value.charCodeAt(i));
            }
        };

        writeString(0, "RIFF");
        view.setUint32(4, 36 + dataLength, true);
        writeString(8, "WAVE");
        writeString(12, "fmt ");
        view.setUint32(16, 16, true);
        view.setUint16(20, format, true);
        view.setUint16(22, numberOfChannels, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * blockAlign, true);
        view.setUint16(32, blockAlign, true);
        view.setUint16(34, bitDepth, true);
        writeString(36, "data");
        view.setUint32(40, dataLength, true);

        const channelData = Array.from({ length: numberOfChannels }, (_, channel) => audioBuffer.getChannelData(channel));
        let offset = 44;

        for (let sampleIndex = 0; sampleIndex < audioBuffer.length; sampleIndex += 1) {
            for (let channelIndex = 0; channelIndex < numberOfChannels; channelIndex += 1) {
                const sample = Math.max(-1, Math.min(1, channelData[channelIndex][sampleIndex]));
                const intSample = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
                view.setInt16(offset, intSample, true);
                offset += bytesPerSample;
            }
        }

        return new Blob([buffer], { type: "audio/wav" });
    };

    const convertBlobToWav = async (audioBlob: Blob) => {
        if (typeof window === "undefined") {
            throw new Error("브라우저 환경에서만 WAV 변환이 가능합니다.");
        }

        const arrayBuffer = await audioBlob.arrayBuffer();
        const audioContext = new AudioContext();

        try {
            const decodedAudio = await audioContext.decodeAudioData(arrayBuffer);
            return encodeWav(decodedAudio);
        } finally {
            void audioContext.close();
        }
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

                    convertBlobToWav(audioBlob)
                        .then((wavBlob) => {
                            const nextAudioUrl = URL.createObjectURL(wavBlob);

                            setRecordedAudioBlob(wavBlob);
                            setRecordedAudioUrl(nextAudioUrl);
                            setRecordedDurationMs(duration);
                            setRecordedFileLabel(`recording_${new Date().getTime()}.wav`);
                            setRecordingState("review");
                        })
                        .catch((err: unknown) => {
                            reportError(err, { context: "audio-recorder", phase: "wav-convert" });
                            setRecordingError("녹음 파일을 WAV로 변환하지 못했습니다. 다시 시도해주세요.");
                            setRecordingState("idle");
                        });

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
            } catch (err: unknown) {
                reportError(err, { context: "audio-recorder", phase: "permission" });
                // getUserMedia 가 던지는 표준 오류명별로 actionable 메시지를 분기.
                // 모두 동일 메시지를 보여주면 학습자가 "권한 거부"·"장치 부재"·
                // "다른 앱이 점유 중" 을 구분할 수 없다.
                const errName = err instanceof Error ? err.name : "";
                let message: string;
                switch (errName) {
                    case "NotAllowedError":
                    case "SecurityError":
                        message = "마이크 권한이 거부됐어요. 브라우저 주소창 옆 자물쇠 아이콘에서 권한을 허용해 주세요.";
                        break;
                    case "NotFoundError":
                    case "OverconstrainedError":
                        message = "사용할 수 있는 마이크 장치를 찾지 못했어요. 마이크가 연결되어 있는지 확인해 주세요.";
                        break;
                    case "NotReadableError":
                    case "AbortError":
                        message = "다른 앱이나 탭에서 마이크를 사용 중이에요. 사용 중인 앱을 닫고 다시 시도해 주세요.";
                        break;
                    default:
                        message = "마이크를 시작하지 못했어요. 잠시 후 다시 시도해 주세요.";
                }
                setRecordingError(message);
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
    };
}

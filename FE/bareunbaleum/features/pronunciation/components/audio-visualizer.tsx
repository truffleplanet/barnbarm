"use client";

import { useEffect, useRef, useState } from "react";
import { Activity } from "lucide-react";

import { cn } from "@/lib/utils";

interface AudioVisualizerProps {
    active: boolean;
    className?: string;
}

const IDLE_BARS = [16, 28, 20, 42, 24, 34, 18, 46, 30, 22, 38, 26, 44, 18, 32, 24, 36, 20];

export function AudioVisualizer({ active, className }: AudioVisualizerProps) {
    const canvasRef = useRef<HTMLCanvasElement | null>(null);
    const animationRef = useRef<number | null>(null);
    const [permissionState, setPermissionState] = useState<"idle" | "listening" | "blocked">("idle");

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas) return;

        const context = canvas.getContext("2d");
        if (!context) return;

        const drawIdle = () => {
            const width = canvas.clientWidth;
            const height = canvas.clientHeight;
            const ratio = window.devicePixelRatio || 1;

            canvas.width = Math.floor(width * ratio);
            canvas.height = Math.floor(height * ratio);
            context.setTransform(ratio, 0, 0, ratio, 0, 0);
            context.clearRect(0, 0, width, height);

            const gap = 5;
            const barWidth = Math.max(4, (width - gap * (IDLE_BARS.length - 1)) / IDLE_BARS.length);

            IDLE_BARS.forEach((value, index) => {
                const x = index * (barWidth + gap);
                const barHeight = (value / 100) * height;
                const y = (height - barHeight) / 2;

                context.fillStyle = "rgba(122, 85, 53, 0.22)";
                context.fillRect(x, y, barWidth, barHeight);
            });
        };

        if (!active) {
            setPermissionState("idle");
            drawIdle();
            return;
        }

        let audioContext: AudioContext | null = null;
        let mediaStream: MediaStream | null = null;
        let analyser: AnalyserNode | null = null;
        let cancelled = false;

        const draw = () => {
            if (!analyser || cancelled) return;

            const width = canvas.clientWidth;
            const height = canvas.clientHeight;
            const ratio = window.devicePixelRatio || 1;
            const frequencyData = new Uint8Array(analyser.frequencyBinCount);

            canvas.width = Math.floor(width * ratio);
            canvas.height = Math.floor(height * ratio);
            context.setTransform(ratio, 0, 0, ratio, 0, 0);
            analyser.getByteFrequencyData(frequencyData);
            context.clearRect(0, 0, width, height);

            const barCount = 36;
            const gap = 3;
            const barWidth = Math.max(3, (width - gap * (barCount - 1)) / barCount);
            const sampleSize = Math.floor(frequencyData.length / barCount);

            for (let index = 0; index < barCount; index += 1) {
                const start = index * sampleSize;
                const sample = frequencyData.slice(start, start + sampleSize);
                const average = sample.reduce((sum, value) => sum + value, 0) / Math.max(1, sample.length);
                const normalized = Math.max(0.08, average / 255);
                const barHeight = normalized * height;
                const x = index * (barWidth + gap);
                const y = (height - barHeight) / 2;
                const warm = 190 + Math.floor(normalized * 45);

                context.fillStyle = `rgb(${warm}, ${122 + Math.floor(normalized * 65)}, ${76})`;
                context.fillRect(x, y, barWidth, barHeight);
            }

            animationRef.current = requestAnimationFrame(draw);
        };

        const start = async () => {
            try {
                mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
                if (cancelled) return;

                audioContext = new AudioContext();
                const source = audioContext.createMediaStreamSource(mediaStream);
                analyser = audioContext.createAnalyser();
                analyser.fftSize = 1024;
                analyser.smoothingTimeConstant = 0.82;
                source.connect(analyser);
                setPermissionState("listening");
                draw();
            } catch {
                setPermissionState("blocked");
                drawIdle();
            }
        };

        void start();

        return () => {
            cancelled = true;
            if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
            mediaStream?.getTracks().forEach((track) => track.stop());
            void audioContext?.close();
        };
    }, [active]);

    return (
        <div
            className={cn(
                "w-full rounded-2xl border border-[var(--color-border)] bg-white/80 px-4 py-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.75)]",
                active && "border-[var(--color-primary-400)] bg-[#fff9ec]",
                className,
            )}
        >
            <div className="mb-2 flex items-center justify-between gap-3">
                <span className="text-xs font-medium text-[var(--color-text-secondary)]">{permissionState === "blocked" ? "마이크 권한 필요" : active ? "녹음 입력 감지 중" : "대기 중"}</span>
            </div>
            <canvas ref={canvasRef} className="h-24 w-full" aria-hidden="true" />
        </div>
    );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronRight, Timer } from "lucide-react";
import { Button } from "@/components/ui/button";

const AUTO_ADVANCE_DELAY_MS = 3000;

interface NextQuestionPanelProps {
    nextQuestion: string;
    isLoading?: boolean;
    onNext: () => void;
    autoAdvance?: boolean;
    onAutoAdvanceToggle?: (enabled: boolean) => void;
}

/**
 * 다음 질문 패널 — result 화면 하단에 표시.
 *
 * - nextQuestion 텍스트를 미리 보여주고 "다음 질문으로" 버튼을 제공.
 * - autoAdvance=true 시 3초 후 자동으로 onNext 호출.
 *   CountdownBar가 남은 시간을 시각적으로 표시.
 * - 토글 버튼으로 자동 진행 on/off 가능.
 */
export function NextQuestionPanel({
    nextQuestion,
    isLoading = false,
    onNext,
    autoAdvance = false,
    onAutoAdvanceToggle,
}: NextQuestionPanelProps) {
    const [countdown, setCountdown] = useState(AUTO_ADVANCE_DELAY_MS);
    const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
    const firedRef = useRef(false);

    useEffect(() => {
        if (!autoAdvance) {
            setCountdown(AUTO_ADVANCE_DELAY_MS);
            firedRef.current = false;
            if (intervalRef.current) {
                clearInterval(intervalRef.current);
                intervalRef.current = null;
            }
            return;
        }

        firedRef.current = false;
        setCountdown(AUTO_ADVANCE_DELAY_MS);

        intervalRef.current = setInterval(() => {
            setCountdown((prev) => {
                if (prev <= 100) {
                    if (intervalRef.current) {
                        clearInterval(intervalRef.current);
                        intervalRef.current = null;
                    }
                    if (!firedRef.current) {
                        firedRef.current = true;
                        onNext();
                    }
                    return 0;
                }
                return prev - 100;
            });
        }, 100);

        return () => {
            if (intervalRef.current) {
                clearInterval(intervalRef.current);
                intervalRef.current = null;
            }
        };
        // onNext는 deps에서 제외 — stable ref로 처리
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [autoAdvance]);

    const progressPct = (countdown / AUTO_ADVANCE_DELAY_MS) * 100;

    return (
        <div className="rounded-[24px] border border-[var(--color-primary-300)] bg-[var(--color-primary-100)] px-6 py-5 shadow-[0_4px_16px_rgba(91,58,41,0.06)]">
            <div className="mb-3 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                    <ChevronRight className="h-4 w-4 text-[var(--color-primary-500)]" />
                    <p className="text-sm font-semibold text-[var(--color-primary-500)]">다음 질문</p>
                </div>
                {onAutoAdvanceToggle && (
                    <button
                        type="button"
                        onClick={() => onAutoAdvanceToggle(!autoAdvance)}
                        className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                            autoAdvance
                                ? "bg-[var(--color-primary-400)] text-[var(--color-brown-500)]"
                                : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border border-[var(--color-border)]"
                        }`}
                    >
                        <Timer className="h-3 w-3" />
                        자동 진행 {autoAdvance ? "ON" : "OFF"}
                    </button>
                )}
            </div>

            <p className="mb-4 text-base font-bold leading-8 text-[var(--color-text-primary)]">{nextQuestion}</p>

            {autoAdvance && (
                <div className="mb-4">
                    <div className="flex items-center justify-between mb-1">
                        <span className="text-xs text-[var(--color-text-secondary)]">
                            {Math.ceil(countdown / 1000)}초 후 자동 진행
                        </span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-[var(--color-border)] overflow-hidden">
                        <div
                            className="h-full rounded-full bg-[var(--color-primary-400)] transition-all duration-100"
                            style={{ width: `${progressPct}%` }}
                        />
                    </div>
                </div>
            )}

            <Button
                onClick={onNext}
                disabled={isLoading}
                className="w-full bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)] disabled:opacity-60"
            >
                {isLoading ? "불러오는 중..." : "다음 질문으로 이동"}
                <ChevronRight className="ml-1 h-4 w-4" />
            </Button>
        </div>
    );
}

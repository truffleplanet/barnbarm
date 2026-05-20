"use client";

import { CheckCircle2, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

interface AnalysisProgressProps {
    isActive: boolean;
    isComplete?: boolean;
    statusText?: string;
    className?: string;
}

export function AnalysisProgress({
    isActive,
    isComplete = false,
    statusText,
    className,
}: AnalysisProgressProps) {
    if (!isActive && !isComplete) return null;

    const label = isComplete
        ? "분석이 완료되었습니다."
        : statusText || "분석 중입니다. 잠시만 기다려 주세요.";

    return (
        <div
            role="status"
            aria-live="polite"
            aria-label={label}
            className={cn(
                "mx-auto flex w-full max-w-md items-center justify-center gap-3 rounded-2xl border border-[rgba(122,85,53,0.12)] bg-white/85 px-5 py-4 text-center shadow-[0_10px_24px_rgba(91,58,41,0.06)]",
                className,
            )}
        >
            <span
                className={cn(
                    "text-sm font-semibold leading-6 sm:text-base",
                    isComplete
                        ? "text-[var(--color-success)]"
                        : "text-[var(--color-text-primary)]",
                )}
            >
                {label}
            </span>
            <div
                className={cn(
                    "flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
                    isComplete
                        ? "bg-[var(--color-success)]/15 text-[var(--color-success)]"
                        : "bg-[var(--color-brown-100)] text-[var(--color-brown-400)]",
                )}
            >
                {isComplete ? (
                    <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                ) : (
                    <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                )}
            </div>
        </div>
    );
}

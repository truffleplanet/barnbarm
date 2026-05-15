"use client";

import { useEffect } from "react";
import { reportFatal } from "@/lib/reporter";

interface ErrorPageProps {
    error: Error & { digest?: string };
    reset: () => void;
}

/**
 * Next.js App Router — route-level Error Boundary (LS5).
 * 라우트 세그먼트에서 발생한 미처리 에러를 캡처하고 reporter.fatal 호출.
 */
export default function ErrorPage({ error, reset }: ErrorPageProps) {
    useEffect(() => {
        reportFatal(error, {
            context: "error-boundary",
            ...(error.digest ? { digest: error.digest } : {}),
        });
    }, [error]);

    return (
        <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--color-bg)] px-4">
            <div className="w-full max-w-md rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-8 text-center shadow-sm">
                <h1 className="mb-2 text-xl font-bold text-[var(--color-text-primary)]">페이지를 불러올 수 없어요</h1>
                <p className="mb-6 text-sm text-[var(--color-text-secondary)]">일시적인 오류가 발생했습니다. 다시 시도해 주세요.</p>
                <button
                    type="button"
                    onClick={reset}
                    className="rounded-xl bg-[var(--color-primary)] px-6 py-2.5 text-sm font-semibold text-white hover:opacity-90 active:opacity-80"
                >
                    다시 시도
                </button>
            </div>
        </div>
    );
}

"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Target, Trophy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { getPlacementStatus } from "@/features/placement/api/placement-api";
import type { PlacementStatus } from "@/features/placement/types/placement";
import { reportError } from "@/lib/reporter";

const LEVEL_LABEL: Record<"BEGINNER" | "INTERMEDIATE" | "ADVANCED", string> = {
    BEGINNER: "초급",
    INTERMEDIATE: "중급",
    ADVANCED: "고급",
};

/**
 * P3.15 — 마이페이지에 보여지는 placement 결과 요약 카드.
 *
 * - 미완료: "맞춤 진단 받기" CTA.
 * - 완료:   레벨 + 약점 TOP 3 라벨 + 추천 카테고리 노출.
 *
 * 비로그인 / 로딩 실패 시에는 카드 자체를 렌더하지 않는다(상위 layout 영향 최소화).
 */
export function PlacementSummaryCard() {
    const [status, setStatus] = useState<PlacementStatus | null>(null);
    const [isLoading, setIsLoading] = useState(true);
    const [hasError, setHasError] = useState(false);

    useEffect(() => {
        let cancelled = false;
        (async () => {
            try {
                const result = await getPlacementStatus();
                if (!cancelled) {
                    setStatus(result);
                    setIsLoading(false);
                }
            } catch (error) {
                if (cancelled) return;
                reportError(error, { context: "placement-summary", operation: "load" });
                setHasError(true);
                setIsLoading(false);
            }
        })();
        return () => {
            cancelled = true;
        };
    }, []);

    if (isLoading || hasError) {
        // 카드 자체를 숨김 — analytics 페이지 전체 UX 가 placement 로딩에 의존하지 않도록.
        return null;
    }

    if (!status?.placementCompleted || !status.level || !status.recommendedStartCategory) {
        return (
            <section className="rounded-2xl border border-[var(--color-border)] bg-[linear-gradient(135deg,#fff9ec_0%,#ffffff_100%)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)]">
                <div className="flex items-center justify-between gap-4">
                    <div>
                        <p className="text-xs font-medium uppercase tracking-[0.16em] text-[var(--color-brown-300)]">
                            맞춤 진단
                        </p>
                        <h2 className="mt-1 text-lg font-bold text-[var(--color-text-primary)]">
                            아직 진단을 받지 않으셨어요
                        </h2>
                        <p className="mt-1 text-sm text-[var(--color-text-secondary)]">
                            5~7 문장을 읽고 본인의 레벨과 약점을 확인해 보세요.
                        </p>
                    </div>
                    <Button
                        asChild
                        className="h-10 rounded-full bg-[var(--color-brown-500)] px-4 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                    >
                        <Link href="/onboarding/placement">
                            진단 시작
                            <ArrowRight className="ml-1.5 h-4 w-4" />
                        </Link>
                    </Button>
                </div>
            </section>
        );
    }

    const weak = status.weakSignatures ?? [];

    return (
        <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)]">
            <div className="flex items-start justify-between gap-4">
                <div className="flex items-center gap-3">
                    <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                        <Trophy className="h-5 w-5" />
                    </span>
                    <div>
                        <p className="text-xs font-medium uppercase tracking-[0.16em] text-[var(--color-brown-300)]">
                            맞춤 진단 결과
                        </p>
                        <h2 className="text-lg font-bold text-[var(--color-text-primary)]">
                            {LEVEL_LABEL[status.level]} 레벨
                        </h2>
                    </div>
                </div>
                <Button
                    asChild
                    variant="outline"
                    className="h-9 rounded-full border-[var(--color-border)] bg-white px-4 text-sm"
                >
                    <Link href="/onboarding/placement?retake=1">다시 진단 받기</Link>
                </Button>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl bg-[var(--color-primary-100)]/40 p-4">
                    <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.12em] text-[var(--color-brown-300)]">
                        <Target className="h-3.5 w-3.5" />
                        약점 TOP {Math.min(3, weak.length)}
                    </div>
                    {weak.length === 0 ? (
                        <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
                            특별히 약한 패턴은 발견되지 않았어요.
                        </p>
                    ) : (
                        <ul className="mt-2 flex flex-wrap gap-2">
                            {weak.slice(0, 3).map((sig) => (
                                <li
                                    key={sig.l1Signature}
                                    className="rounded-full bg-white px-3 py-1 text-xs font-medium text-[var(--color-text-primary)]"
                                >
                                    {sig.label}
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
                <div className="rounded-xl bg-[var(--color-primary-100)]/40 p-4">
                    <p className="text-xs font-medium uppercase tracking-[0.12em] text-[var(--color-brown-300)]">
                        추천 시작
                    </p>
                    <p className="mt-2 font-pretendard text-base font-semibold text-[var(--color-text-primary)]">
                        {status.recommendedStartCategory}
                    </p>
                    <Button
                        asChild
                        size="sm"
                        variant="link"
                        className="mt-1 h-auto p-0 text-[var(--color-brown-500)]"
                    >
                        <Link href="/conversation">
                            회화 시작하기
                            <ArrowRight className="ml-1 h-3.5 w-3.5" />
                        </Link>
                    </Button>
                </div>
            </div>
        </section>
    );
}

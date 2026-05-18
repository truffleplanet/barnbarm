"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
    Activity,
    AlertTriangle,
    ArrowRight,
    BookmarkCheck,
    CalendarDays,
    Info,
    Mic,
    Sparkles,
    TrendingUp,
} from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { ArticulationGuideCard } from "@/features/articulation/components/articulation-guide-card";
import { getUserAnalytics } from "@/features/user-analytics/api/get-analytics";
import { pickRecommendationTag } from "@/features/user-analytics/utils/weak-to-tag";
import type { UserAnalyticsResult, WeakSignatureItem } from "@/features/user-analytics/types/analytics";
import { PlacementSummaryCard } from "@/features/placement/components/placement-summary-card";
import { RecommendationPanel } from "@/features/recommendation/components/recommendation-panel";
import { useLearnerL1 } from "@/features/recommendation/utils/use-learner-l1";
import type { NormalizedApiError } from "@/lib/api/types";
import { AUTH_CHANGE_EVENT, getAccessToken } from "@/lib/auth/token-store";
import { cn } from "@/lib/utils";

const DAY_LABELS = ["일", "월", "화", "수", "목", "금", "토"];

function formatDayLabel(date: Date): string {
    return DAY_LABELS[date.getDay()];
}

function formatShortDate(date: Date): string {
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${month}.${day}`;
}

function parseIsoDate(value: string): Date {
    // BE 가 "YYYY-MM-DD" 문자열을 그대로 보냄. 시간대 보정 없이 로컬 day 로 해석.
    const [year, month, day] = value.split("-").map((part) => Number(part));
    return new Date(year, (month ?? 1) - 1, day ?? 1);
}

function formatPercent(value: number | null | undefined): string {
    if (value === null || value === undefined || Number.isNaN(value)) return "—";
    return `${Math.round(value * 100)}%`;
}

function getErrorMessage(error: unknown, fallback: string): string {
    if (typeof error === "object" && error !== null && "message" in error) {
        const message = (error as NormalizedApiError).message;
        if (typeof message === "string" && message.length > 0) return message;
    }
    return fallback;
}

/**
 * 학습 분석 마이페이지 메인 클라이언트 컴포넌트.
 * 비로그인 상태면 로그인 유도 카드를 그리고, 로그인 후엔 5개 카드(현황 / 음운 변화 /
 * L1 시그니처 / 최근 7일 활동 / 추천 문장) + 정확도 추세를 표시한다.
 */
export default function AnalyticsPageClient() {
    const router = useRouter();
    const userL1 = useLearnerL1();
    const [analytics, setAnalytics] = useState<UserAnalyticsResult | null>(null);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState("");
    const [isAuthed, setIsAuthed] = useState<boolean | null>(null);

    useEffect(() => {
        // 브라우저에서만 토큰 확인. SSR 단계에서는 isAuthed=null 로 두고 placeholder 렌더.
        const sync = () => setIsAuthed(Boolean(getAccessToken()));
        sync();

        // 로그인/로그아웃 이벤트에 반응해 페이지를 자동으로 다시 채운다.
        window.addEventListener(AUTH_CHANGE_EVENT, sync);
        window.addEventListener("storage", sync);
        return () => {
            window.removeEventListener(AUTH_CHANGE_EVENT, sync);
            window.removeEventListener("storage", sync);
        };
    }, []);

    const loadAnalytics = useCallback(async () => {
        setIsLoading(true);
        setError("");
        try {
            const data = await getUserAnalytics();
            setAnalytics(data);
        } catch (loadError) {
            setError(getErrorMessage(loadError, "학습 분석을 불러오지 못했어요."));
        } finally {
            setIsLoading(false);
        }
    }, []);

    useEffect(() => {
        if (isAuthed === true) {
            void loadAnalytics();
        }
        if (isAuthed === false) {
            setIsLoading(false);
        }
    }, [isAuthed, loadAnalytics]);

    const recommendationTag = useMemo(
        () =>
            analytics
                ? pickRecommendationTag(analytics.weakPhonologicalProcesses, analytics.weakL1Signatures)
                : null,
        [analytics],
    );

    const handleSentenceSelect = (sentence: string) => {
        const params = new URLSearchParams({ q: sentence });
        router.push(`/speech?${params.toString()}`);
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-5xl px-4 py-8 sm:py-10">
                {isAuthed === false ? (
                    <UnauthedHero onLoginClick={() => router.push("/?login=1")} />
                ) : (
                    <section className="space-y-6">
                        <PageHeader nickname={analytics?.nickname ?? null} streak={analytics?.attendanceStreak ?? null} />

                        {isLoading ? (
                            <LoadingState />
                        ) : error ? (
                            <ErrorState message={error} onRetry={() => void loadAnalytics()} />
                        ) : analytics === null ? null : (
                            <AnalyticsContent
                                analytics={analytics}
                                userL1={userL1}
                                recommendationTag={recommendationTag}
                                onSentenceSelect={handleSentenceSelect}
                            />
                        )}
                    </section>
                )}
            </main>
        </div>
    );
}

function PageHeader({ nickname, streak }: { nickname: string | null; streak: number | null }) {
    return (
        <header className="space-y-2">
            <h1 className="text-3xl font-bold text-[var(--color-text-primary)] sm:text-[2rem]">
                학습 분석
            </h1>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm leading-6 text-[var(--color-text-secondary)] sm:text-base">
                    {nickname
                        ? `${nickname}님의 최근 연습 흐름과 약점을 한눈에 보세요.`
                        : "최근 연습 흐름과 약점을 한눈에 보세요."}
                </p>
                {streak !== null && streak > 0 && (
                    <span
                        className="inline-flex w-fit select-none items-center gap-1 self-start rounded-full bg-[var(--color-brown-400)] px-2.5 py-1 text-xs font-medium text-[var(--color-primary-100)] sm:self-auto"
                        aria-label={`연속 학습 ${streak}일`}
                    >
                        <span aria-hidden="true">🌰</span>
                        <span>{streak === 1 ? "1일째" : `${streak}일 연속`}</span>
                    </span>
                )}
            </div>
        </header>
    );
}

function LoadingState() {
    return (
        <div className="space-y-4">
            <div className="flex items-center gap-2 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-3 text-sm text-[var(--color-text-secondary)]">
                <Spinner className="size-4 text-[var(--color-brown-400)]" />
                학습 분석을 불러오는 중이에요.
            </div>
            <div className="grid gap-4 md:grid-cols-3">
                <Skeleton className="h-24 rounded-2xl bg-[var(--color-primary-200)]" />
                <Skeleton className="h-24 rounded-2xl bg-[var(--color-primary-200)]" />
                <Skeleton className="h-24 rounded-2xl bg-[var(--color-primary-200)]" />
            </div>
            <div className="grid gap-4 md:grid-cols-2">
                <Skeleton className="h-56 rounded-2xl bg-[var(--color-primary-200)]" />
                <Skeleton className="h-56 rounded-2xl bg-[var(--color-primary-200)]" />
            </div>
            <Skeleton className="h-40 rounded-2xl bg-[var(--color-primary-200)]" />
        </div>
    );
}

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
    return (
        <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center shadow-[0_14px_34px_rgba(91,58,41,0.05)]">
            <p className="text-lg font-bold text-[var(--color-text-primary)]">학습 분석을 불러오지 못했어요.</p>
            <p className="mt-2 text-sm leading-6 text-[var(--color-text-secondary)]">잠시 후 다시 시도해 주세요.</p>
            <p className="mt-3 text-xs text-[var(--color-text-secondary)]">{message}</p>
            <Button
                type="button"
                variant="outline"
                onClick={onRetry}
                className="mt-5 rounded-2xl border-[var(--color-border)] bg-white text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
            >
                다시 시도
            </Button>
        </div>
    );
}

function UnauthedHero({ onLoginClick }: { onLoginClick: () => void }) {
    return (
        <section className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-10">
            <span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                <Activity className="h-6 w-6" />
            </span>
            <h1 className="text-2xl font-bold text-[var(--color-text-primary)] sm:text-3xl">학습 분석을 보려면 로그인하세요.</h1>
            <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-[var(--color-text-secondary)] sm:text-base">
                로그인하면 오답노트, 약점 음운 변화, 추천 문장이 모두 한 화면에서 정리돼요.
            </p>
            <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-center">
                <Button
                    type="button"
                    onClick={onLoginClick}
                    className="h-11 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                >
                    로그인하기
                </Button>
                <Button
                    asChild
                    variant="outline"
                    className="h-11 rounded-full border-[var(--color-brown-200)] bg-white px-6 text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
                >
                    <Link href="/speech">먼저 발음 연습하기</Link>
                </Button>
            </div>
        </section>
    );
}

/**
 * 모든 분석 카드를 묶는 그리드. 신규 사용자(=시도 0회) 일 때는 안내 hero 로 대체.
 */
function AnalyticsContent({
    analytics,
    userL1,
    recommendationTag,
    onSentenceSelect,
}: {
    analytics: UserAnalyticsResult;
    userL1: ReturnType<typeof useLearnerL1>;
    recommendationTag: ReturnType<typeof pickRecommendationTag>;
    onSentenceSelect: (sentence: string) => void;
}) {
    const isNewUser = analytics.totalPractices === 0;

    if (isNewUser) {
        // 신규 사용자에게도 placement 진입 유도 카드는 우선 노출 — 진단 결과가 곧
        // analytics 의 출발점이 되므로 NewUserHero 위에 함께 배치한다.
        return (
            <div className="space-y-6">
                <PlacementSummaryCard />
                <NewUserHero />
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <MetricsRow analytics={analytics} />

            {/* P3.15 — placement 결과 / 진단 유도 카드 */}
            <PlacementSummaryCard />

            <div className="grid gap-4 lg:grid-cols-2">
                <WeakProcessCard items={analytics.weakPhonologicalProcesses} />
                <WeakSignatureCard items={analytics.weakL1Signatures} userL1={userL1 ?? null} />
            </div>

            <RecentActivityCard activity={analytics.recentActivity} accuracy={analytics.accuracyTrend} />

            <RecommendationPanel
                userL1={userL1 ?? null}
                onSelect={onSentenceSelect}
                tagFilter={recommendationTag}
                title="약점 보강 추천 문장"
                className="w-full"
            />
        </div>
    );
}

function NewUserHero() {
    return (
        <section className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-10">
            <span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                <Sparkles className="h-6 w-6" />
            </span>
            <h2 className="text-xl font-bold text-[var(--color-text-primary)] sm:text-2xl">
                아직 학습 데이터가 충분하지 않아요.
            </h2>
            <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-[var(--color-text-secondary)] sm:text-base">
                발음 검색에서 문장을 한 번 연습해 보세요. 분석 결과를 저장하면 이곳에 약점이 채워집니다.
            </p>
            <div className="mt-6 flex justify-center">
                <Button
                    asChild
                    className="h-11 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                >
                    <Link href="/speech">
                        발음 연습하러 가기
                        <ArrowRight className="ml-1.5 h-4 w-4" />
                    </Link>
                </Button>
            </div>
        </section>
    );
}

function MetricsRow({ analytics }: { analytics: UserAnalyticsResult }) {
    return (
        <div className="grid gap-4 md:grid-cols-3">
            <MetricCard
                icon={<Mic className="h-5 w-5" />}
                label="총 발음 시도"
                value={analytics.totalPractices.toLocaleString("ko-KR")}
                unit="회"
                accent="bg-[var(--color-primary-100)] text-[var(--color-brown-500)]"
            />
            <MetricCard
                icon={<BookmarkCheck className="h-5 w-5" />}
                label="오답노트 저장"
                value={analytics.totalBookmarks.toLocaleString("ko-KR")}
                unit="개"
                accent="bg-[var(--color-warning)]/15 text-[var(--color-brown-500)]"
            />
            <MetricCard
                icon={<CalendarDays className="h-5 w-5" />}
                label="출석 연속일"
                value={analytics.attendanceStreak.toLocaleString("ko-KR")}
                unit="일"
                accent="bg-[var(--color-success)]/15 text-[var(--color-brown-500)]"
            />
        </div>
    );
}

function MetricCard({
    icon,
    label,
    value,
    unit,
    accent,
}: {
    icon: React.ReactNode;
    label: string;
    value: string;
    unit: string;
    accent: string;
}) {
    return (
        <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)]">
            <div className="flex items-center justify-between gap-3">
                <span className={cn("flex h-9 w-9 items-center justify-center rounded-full", accent)}>
                    {icon}
                </span>
                <span className="text-xs font-medium text-[var(--color-text-secondary)]">{label}</span>
            </div>
            <div className="mt-4 flex items-baseline gap-1">
                <p className="text-3xl font-bold text-[var(--color-text-primary)]">{value}</p>
                <span className="text-sm text-[var(--color-text-secondary)]">{unit}</span>
            </div>
        </div>
    );
}

function WeakProcessCard({ items }: { items: UserAnalyticsResult["weakPhonologicalProcesses"] }) {
    return (
        <BarListCard
            title="자주 틀리는 음운 변화"
            description="피드백에 가장 자주 등장한 음운 변화 5개예요."
            icon={<AlertTriangle className="h-4 w-4" />}
            iconAccent="bg-[var(--color-error)]/12 text-[var(--color-error)]"
            items={items.map((item) => ({ label: item.type, count: item.count }))}
            emptyText="아직 누적된 음운 변화 피드백이 없어요."
        />
    );
}

/**
 * 약점 L1 시그니처 TOP 5 카드.
 *
 * 각 항목을 클릭하면 해당 시그니처의 articulation 가이드 1개를 Dialog로 노출한다.
 * 가이드가 없는 시그니처는 버튼을 비활성화한다.
 *
 * ``userL1`` — 학습자 L1 코드. ArticulationGuideCard의 L1 필터로 전달된다.
 */
function WeakSignatureCard({
    items,
    userL1,
}: {
    items: UserAnalyticsResult["weakL1Signatures"];
    userL1: "ZH" | "JA" | "VI" | null;
}) {
    const [selectedItem, setSelectedItem] = useState<WeakSignatureItem | null>(null);
    const maxCount = items.reduce((max, item) => Math.max(max, item.count), 0);

    return (
        <>
            <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)] sm:p-6">
                <header className="mb-4 flex items-start gap-3">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-brown-100)] text-[var(--color-brown-500)]">
                        <Activity className="h-4 w-4" />
                    </span>
                    <div className="flex-1">
                        <h2 className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg">자주 틀리는 발음 패턴</h2>
                        <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">
                            모국어 영향을 받기 쉬운 발음 패턴 TOP 5예요. 클릭하면 교정 가이드를 볼 수 있어요.
                        </p>
                    </div>
                </header>

                {items.length === 0 ? (
                    <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                        아직 누적된 발음 패턴 데이터가 없어요.
                    </p>
                ) : (
                    <ul className="flex flex-col gap-3" role="list">
                        {items.map((item) => {
                            const ratio = maxCount > 0 ? Math.max(0.08, item.count / maxCount) : 0;
                            return (
                                <li key={`${item.label}-${item.l1Signature}`} className="space-y-1">
                                    <button
                                        type="button"
                                        onClick={() => setSelectedItem(item)}
                                        className="w-full rounded-xl border border-transparent px-1 py-0.5 text-left transition hover:border-[var(--color-primary-300)] hover:bg-[var(--color-primary-100)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]"
                                        aria-label={`${item.label} 발음 가이드 보기`}
                                    >
                                        <div className="flex items-center justify-between gap-2">
                                            <div className="min-w-0 flex-1">
                                                <div className="flex items-center gap-1.5">
                                                    <p className="truncate text-sm font-semibold text-[var(--color-text-primary)]">
                                                        {item.label}
                                                    </p>
                                                    <Info className="h-3 w-3 shrink-0 text-[var(--color-brown-300)]" aria-hidden="true" />
                                                </div>
                                                <p className="truncate text-[11px] text-[var(--color-text-secondary)]">
                                                    {item.l1Signature}
                                                </p>
                                            </div>
                                            <span className="shrink-0 rounded-full bg-[var(--color-brown-500)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-primary-100)]">
                                                {item.count.toLocaleString("ko-KR")}회
                                            </span>
                                        </div>
                                    </button>
                                    <div
                                        className="h-2 w-full overflow-hidden rounded-full bg-[var(--color-brown-100)]"
                                        role="progressbar"
                                        aria-valuenow={item.count}
                                        aria-valuemin={0}
                                        aria-valuemax={maxCount}
                                    >
                                        <div
                                            className="h-full rounded-full bg-[var(--color-primary-500)]"
                                            style={{ width: `${Math.round(ratio * 100)}%` }}
                                        />
                                    </div>
                                </li>
                            );
                        })}
                    </ul>
                )}
            </section>

            {/* 약점 패턴 articulation 가이드 모달 */}
            <Dialog open={selectedItem !== null} onOpenChange={(open) => { if (!open) setSelectedItem(null); }}>
                <DialogContent className="border-[var(--color-border)] bg-[var(--color-surface)] sm:max-w-lg">
                    <DialogHeader>
                        <DialogTitle className="text-lg text-[var(--color-text-primary)]">
                            발음 교정 가이드
                        </DialogTitle>
                        <DialogDescription>
                            {selectedItem?.label} 패턴에 대한 조음 안내예요.
                        </DialogDescription>
                    </DialogHeader>

                    {selectedItem && (
                        <div className="mt-2">
                            <ArticulationGuideCard
                                signatures={[selectedItem.l1Signature]}
                                learnerL1={userL1}
                                maxCount={1}
                            />
                            {/* 가이드 매칭이 없을 때 안내 메시지 */}
                            <p className="mt-3 text-xs leading-5 text-[var(--color-text-secondary)]">
                                해당 패턴의 가이드가 준비 중이거나, 학습자 L1과 매칭되지 않는 경우 카드가 표시되지 않을 수 있어요.
                            </p>
                        </div>
                    )}
                </DialogContent>
            </Dialog>
        </>
    );
}

interface BarListItem {
    label: string;
    sublabel?: string;
    count: number;
}

function BarListCard({
    title,
    description,
    icon,
    iconAccent,
    items,
    emptyText,
}: {
    title: string;
    description: string;
    icon: React.ReactNode;
    iconAccent: string;
    items: BarListItem[];
    emptyText: string;
}) {
    const maxCount = items.reduce((max, item) => Math.max(max, item.count), 0);

    return (
        <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)] sm:p-6">
            <header className="mb-4 flex items-start gap-3">
                <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-full", iconAccent)}>
                    {icon}
                </span>
                <div className="flex-1">
                    <h2 className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg">{title}</h2>
                    <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">{description}</p>
                </div>
            </header>

            {items.length === 0 ? (
                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                    {emptyText}
                </p>
            ) : (
                <ul className="flex flex-col gap-3" role="list">
                    {items.map((item) => {
                        const ratio = maxCount > 0 ? Math.max(0.08, item.count / maxCount) : 0;
                        return (
                            <li key={`${item.label}-${item.sublabel ?? ""}`} className="space-y-1">
                                <div className="flex items-center justify-between gap-2">
                                    <div className="min-w-0 flex-1">
                                        <p className="truncate text-sm font-semibold text-[var(--color-text-primary)]">
                                            {item.label}
                                        </p>
                                        {item.sublabel && (
                                            <p className="truncate text-[11px] text-[var(--color-text-secondary)]">
                                                {item.sublabel}
                                            </p>
                                        )}
                                    </div>
                                    <span className="shrink-0 rounded-full bg-[var(--color-brown-500)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-primary-100)]">
                                        {item.count.toLocaleString("ko-KR")}회
                                    </span>
                                </div>
                                <div
                                    className="h-2 w-full overflow-hidden rounded-full bg-[var(--color-brown-100)]"
                                    role="progressbar"
                                    aria-valuenow={item.count}
                                    aria-valuemin={0}
                                    aria-valuemax={maxCount}
                                >
                                    <div
                                        className="h-full rounded-full bg-[var(--color-primary-500)]"
                                        style={{ width: `${Math.round(ratio * 100)}%` }}
                                    />
                                </div>
                            </li>
                        );
                    })}
                </ul>
            )}
        </section>
    );
}

function RecentActivityCard({
    activity,
    accuracy,
}: {
    activity: UserAnalyticsResult["recentActivity"];
    accuracy: UserAnalyticsResult["accuracyTrend"];
}) {
    const maxCount = activity.reduce((max, item) => Math.max(max, item.count), 0);

    return (
        <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)] sm:p-6">
            <header className="mb-4 flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                        <TrendingUp className="h-4 w-4" />
                    </span>
                    <div>
                        <h2 className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg">최근 7일 활동</h2>
                        <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">
                            매일의 발음 시도 수와 평균 정확도예요.
                        </p>
                    </div>
                </div>
                {accuracy && (accuracy.last7Days !== null || accuracy.last30Days !== null) && (
                    <div className="grid grid-cols-2 gap-3 text-right">
                        <div>
                            <p className="text-[11px] text-[var(--color-text-secondary)]">7일 정확도</p>
                            <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                                {formatPercent(accuracy.last7Days)}
                            </p>
                        </div>
                        <div>
                            <p className="text-[11px] text-[var(--color-text-secondary)]">30일 정확도</p>
                            <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                                {formatPercent(accuracy.last30Days)}
                            </p>
                        </div>
                    </div>
                )}
            </header>

            <div className="grid grid-cols-7 gap-2">
                {activity.map((item) => {
                    const date = parseIsoDate(item.date);
                    const ratio = maxCount > 0 ? Math.max(0.08, item.count / maxCount) : 0;
                    return (
                        <div key={item.date} className="flex flex-col items-center gap-1.5">
                            <div className="flex h-24 w-full items-end justify-center rounded-xl bg-[var(--color-brown-100)] p-1">
                                <div
                                    className={cn(
                                        "w-full rounded-md transition-all",
                                        item.count === 0 ? "bg-[var(--color-border)]" : "bg-[var(--color-primary-500)]",
                                    )}
                                    style={{ height: `${Math.round(ratio * 100)}%` }}
                                    aria-hidden="true"
                                />
                            </div>
                            <div className="text-center text-[10px] leading-3">
                                <p className="font-semibold text-[var(--color-text-primary)]">
                                    {formatDayLabel(date)}
                                </p>
                                <p className="text-[var(--color-text-secondary)]">{formatShortDate(date)}</p>
                            </div>
                            <p className="text-[11px] font-semibold text-[var(--color-brown-500)]">
                                {item.count.toLocaleString("ko-KR")}회
                            </p>
                        </div>
                    );
                })}
            </div>
        </section>
    );
}

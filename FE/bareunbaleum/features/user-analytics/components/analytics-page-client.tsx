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
    Mic,
    Sparkles,
    TrendingUp,
} from "lucide-react";
import {
    BarChart,
    Bar,
    XAxis,
    YAxis,
    Cell,
    ResponsiveContainer,
    Tooltip,
    LineChart,
    Line,
    CartesianGrid,
    PieChart,
    Pie,
    Legend,
} from "recharts";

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
import { VoiceSelectorCard } from "@/features/user-analytics/components/voice-selector-card";
import { useLearnerL1 } from "@/features/recommendation/utils/use-learner-l1";
import { usePlacementWeakness } from "@/features/recommendation/utils/use-placement-weakness";
import { isAuthRequiredError } from "@/lib/api/client";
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

// ── 차트 색상 팔레트 (다크모드에서도 잘 보이는 CSS 토큰 또는 사이트 색상) ──────────

/** 빈도 순위 기반 심각도 색상 — 높을수록 강조 */
const SEVERITY_COLORS = [
    "#c0392b", // rank 1 — 높은 빈도 (red)
    "#e67e22", // rank 2 — 중상 빈도 (orange)
    "#f39c12", // rank 3 — 중간 빈도 (amber)
    "#2980b9", // rank 4 — 낮은 빈도 (blue)
    "#27ae60", // rank 5 — 가장 낮음 (green)
];

/** 도넛 차트용 팔레트 (L1 시그니처 5항목) */
const DONUT_COLORS = ["#b5451b", "#c97d4e", "#d4956a", "#e2b99a", "#ecdec8"];

/**
 * 학습 분석 마이페이지 메인 클라이언트 컴포넌트.
 */
export default function AnalyticsPageClient() {
    const router = useRouter();
    const userL1 = useLearnerL1();
    const placementWeakSignatures = usePlacementWeakness();
    const [analytics, setAnalytics] = useState<UserAnalyticsResult | null>(null);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState("");
    const [isAuthed, setIsAuthed] = useState<boolean | null>(null);

    useEffect(() => {
        const sync = () => setIsAuthed(Boolean(getAccessToken()));
        sync();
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
            // Track-P — 비로그인/세션만료는 글로벌 listener 가 dialog + toast 처리.
            // analytics 페이지는 isAuthed 체크 기반 hero 분기가 이미 존재하므로
            // 여기서는 error 상태로 넘기지 않고 그대로 종료.
            if (isAuthRequiredError(loadError)) {
                setError("");
                return;
            }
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
                                placementWeakSignatures={placementWeakSignatures}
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

function AnalyticsContent({
    analytics,
    userL1,
    recommendationTag,
    placementWeakSignatures,
    onSentenceSelect,
}: {
    analytics: UserAnalyticsResult;
    userL1: ReturnType<typeof useLearnerL1>;
    recommendationTag: ReturnType<typeof pickRecommendationTag>;
    placementWeakSignatures: ReturnType<typeof usePlacementWeakness>;
    onSentenceSelect: (sentence: string) => void;
}) {
    const isNewUser = analytics.totalPractices === 0;

    if (isNewUser) {
        return (
            <div className="space-y-6">
                <PlacementSummaryCard />
                <NewUserHero />
                <VoiceSelectorCard />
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
                placementWeakSignatures={placementWeakSignatures}
                title="약점 보강 추천 문장"
                className="w-full"
            />

            <VoiceSelectorCard />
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
                href="/speech/bookmarks"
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
    href,
}: {
    icon: React.ReactNode;
    label: string;
    value: string;
    unit: string;
    accent: string;
    href?: string;
}) {
    const baseClass =
        "rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)]";

    const body = (
        <>
            <div className="flex items-center justify-between gap-3">
                <span className={cn("flex h-9 w-9 items-center justify-center rounded-full", accent)}>
                    {icon}
                </span>
                <span className="flex items-center gap-1 text-xs font-medium text-[var(--color-text-secondary)]">
                    {label}
                    {href ? <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" /> : null}
                </span>
            </div>
            <div className="mt-4 flex items-baseline gap-1">
                <p className="text-3xl font-bold text-[var(--color-text-primary)]">{value}</p>
                <span className="text-sm text-[var(--color-text-secondary)]">{unit}</span>
            </div>
        </>
    );

    // href가 주어지면 카드 전체를 링크로 — 통계 숫자에서 실제 오답노트 리스트로
    // 바로 이동시키는 진입점. hover/focus 어포던스로 클릭 가능함을 알린다.
    if (href) {
        return (
            <Link
                href={href}
                aria-label={`${label} 보러가기`}
                className={cn(
                    baseClass,
                    "block transition-colors hover:border-[var(--color-brown-200)] hover:bg-[var(--color-primary-100)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]",
                )}
            >
                {body}
            </Link>
        );
    }

    return <div className={baseClass}>{body}</div>;
}

// ── 약점 음운 변화 TOP 5 — 가로 BarChart ────────────────────────────────────────

function WeakProcessCard({ items }: { items: UserAnalyticsResult["weakPhonologicalProcesses"] }) {
    const chartData = items.map((item) => ({ name: item.type, count: item.count }));

    return (
        <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)] sm:p-6">
            <header className="mb-4 flex items-start gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-error)]/12 text-[var(--color-error)]">
                    <AlertTriangle className="h-4 w-4" />
                </span>
                <div className="flex-1">
                    <h2 className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg">자주 틀리는 음운 변화</h2>
                    <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">피드백에 가장 자주 등장한 음운 변화 5개예요.</p>
                </div>
            </header>

            {items.length === 0 ? (
                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                    아직 누적된 음운 변화 피드백이 없어요.
                </p>
            ) : (
                <ResponsiveContainer width="100%" height={Math.max(140, items.length * 44)}>
                    <BarChart
                        data={chartData}
                        layout="vertical"
                        margin={{ top: 0, right: 12, left: 4, bottom: 0 }}
                    >
                        <XAxis type="number" hide />
                        <YAxis
                            type="category"
                            dataKey="name"
                            width={82}
                            tick={{ fontSize: 12, fill: "var(--color-text-primary)", fontWeight: 600 }}
                            tickLine={false}
                            axisLine={false}
                        />
                        <Tooltip
                            cursor={{ fill: "rgba(91,58,41,0.05)" }}
                            contentStyle={{
                                borderRadius: "12px",
                                border: "1px solid var(--color-border)",
                                background: "var(--color-surface)",
                                fontSize: 12,
                            }}
                            formatter={(value: number) => [`${value.toLocaleString("ko-KR")}회`, "빈도"]}
                        />
                        <Bar dataKey="count" radius={[0, 6, 6, 0]} maxBarSize={22}>
                            {chartData.map((_, i) => (
                                <Cell key={i} fill={SEVERITY_COLORS[i] ?? SEVERITY_COLORS[SEVERITY_COLORS.length - 1]} />
                            ))}
                        </Bar>
                    </BarChart>
                </ResponsiveContainer>
            )}
        </section>
    );
}

// ── L1 시그니처 분포 — 도넛 PieChart ───────────────────────────────────────────

function WeakSignatureCard({
    items,
    userL1,
}: {
    items: UserAnalyticsResult["weakL1Signatures"];
    userL1: "ZH" | "JA" | "VI" | null;
}) {
    const [selectedItem, setSelectedItem] = useState<WeakSignatureItem | null>(null);

    const pieData = items.map((item) => ({
        name: item.label,
        value: item.count,
        l1Signature: item.l1Signature,
        raw: item,
    }));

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
                    <ResponsiveContainer width="100%" height={220}>
                        <PieChart>
                            <Pie
                                data={pieData}
                                cx="50%"
                                cy="50%"
                                innerRadius={52}
                                outerRadius={80}
                                paddingAngle={3}
                                dataKey="value"
                                onClick={(entry) => {
                                    if (entry && typeof entry.raw === "object") {
                                        setSelectedItem(entry.raw as WeakSignatureItem);
                                    }
                                }}
                                style={{ cursor: "pointer" }}
                            >
                                {pieData.map((_, i) => (
                                    <Cell key={i} fill={DONUT_COLORS[i] ?? DONUT_COLORS[DONUT_COLORS.length - 1]} stroke="none" />
                                ))}
                            </Pie>
                            <Tooltip
                                contentStyle={{
                                    borderRadius: "12px",
                                    border: "1px solid var(--color-border)",
                                    background: "var(--color-surface)",
                                    fontSize: 12,
                                }}
                                formatter={(value: number) => [`${value.toLocaleString("ko-KR")}회`, "빈도"]}
                            />
                            <Legend
                                iconType="circle"
                                iconSize={8}
                                wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
                                formatter={(value: string) => (
                                    <span style={{ color: "var(--color-text-primary)" }}>{value}</span>
                                )}
                            />
                        </PieChart>
                    </ResponsiveContainer>
                )}

                {items.length > 0 && (
                    <p className="mt-1 text-center text-[10px] text-[var(--color-text-secondary)]">
                        조각을 클릭하면 교정 가이드를 볼 수 있어요
                    </p>
                )}
            </section>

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

// ── 최근 7일 활동 — LineChart ────────────────────────────────────────────────────

function RecentActivityCard({
    activity,
    accuracy,
}: {
    activity: UserAnalyticsResult["recentActivity"];
    accuracy: UserAnalyticsResult["accuracyTrend"];
}) {
    const chartData = activity.map((item) => {
        const date = parseIsoDate(item.date);
        return {
            label: `${formatDayLabel(date)} ${formatShortDate(date)}`,
            count: item.count,
            date: item.date,
        };
    });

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
                            매일의 발음 시도 수예요.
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

            <ResponsiveContainer width="100%" height={180}>
                <LineChart data={chartData} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-brown-100)" vertical={false} />
                    <XAxis
                        dataKey="label"
                        tick={{ fontSize: 10, fill: "var(--color-text-secondary)" }}
                        tickLine={false}
                        axisLine={false}
                    />
                    <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 10, fill: "var(--color-text-secondary)" }}
                        tickLine={false}
                        axisLine={false}
                    />
                    <Tooltip
                        contentStyle={{
                            borderRadius: "12px",
                            border: "1px solid var(--color-border)",
                            background: "var(--color-surface)",
                            fontSize: 12,
                        }}
                        formatter={(value: number) => [`${value.toLocaleString("ko-KR")}회`, "발음 시도"]}
                        labelStyle={{ color: "var(--color-text-secondary)", fontWeight: 600 }}
                    />
                    <Line
                        type="monotone"
                        dataKey="count"
                        stroke="#b5451b"
                        strokeWidth={2.5}
                        dot={{ fill: "#b5451b", r: 4, strokeWidth: 0 }}
                        activeDot={{ r: 6, fill: "#c97d4e" }}
                    />
                </LineChart>
            </ResponsiveContainer>
        </section>
    );
}

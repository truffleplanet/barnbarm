"use client";

import Image from "next/image";
import Link from "next/link";
import { ArrowRight, BookMarked, Brain, Mic, PlayCircle, Sparkles, Stars, Waves, type LucideIcon } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RECOMMENDED_SENTENCES } from "@/features/recommendation/data/sentences";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n/use-translation";
import type { MessageKey } from "@/lib/i18n/messages";

// 홈 CTA 섹션에 노출할 미리보기 문장 (2개). doc §4 TOP 30에서 화자 다양성
// 가장 높은 carrier-phrase 1개 + 종성 ㄹ 자극 서술문 1개를 골라 다양성을 보였다.
const PREVIEW_SENTENCES = [
    RECOMMENDED_SENTENCES.find((s) => s.text === "휴가 때 어디에 여행 가고 싶어요?"),
    RECOMMENDED_SENTENCES.find((s) => s.text === "내일은 비가 올 리가 없다."),
].filter((s): s is NonNullable<typeof s> => s !== undefined);

const analysisFlow: { labelKey: MessageKey; title: string; description: string; icon: LucideIcon }[] = [
    {
        labelKey: "home.step.listen",
        title: "표준 발음을 듣고",
        description: "먼저 정확한 소리를 귀에 익혀요.",
        icon: PlayCircle,
    },
    {
        labelKey: "home.step.record",
        title: "직접 말해 보고",
        description: "내 발음을 녹음해 바로 비교해요.",
        icon: Mic,
    },
    {
        labelKey: "home.step.analyze",
        title: "AI 피드백을 받아요",
        description: "어떤 소리가 다른지 바로 확인해요.",
        icon: Brain,
    },
];

const reviewPoints = ["틀린 발음을 저장해 다시 꺼내 볼 수 있어요.", "반복해서 듣고 복습하며 약한 소리를 줄여요.", "학습 기록이 끊기지 않게 오답 중심으로 이어져요."];

function Section({ className, children }: { className?: string; children: React.ReactNode }) {
    return (
        <section className={cn("snap-start snap-always", className)}>
            <div className="mx-auto flex min-h-[calc(100svh-3.5rem)] max-w-7xl items-center px-4 py-8 sm:px-6 sm:py-10 lg:px-8">{children}</div>
        </section>
    );
}

export default function HomePage() {
    const t = useT();

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="h-[calc(100svh-3.5rem)] snap-y snap-mandatory overflow-y-auto scroll-smooth">
                <Section className="bg-[radial-gradient(circle_at_top_left,rgba(255,216,107,0.45),transparent_32%),radial-gradient(circle_at_80%_20%,rgba(166,134,94,0.18),transparent_24%),linear-gradient(180deg,#fffaf3_0%,#fff4dd_100%)]">
                    <div className="grid w-full gap-8 lg:grid-cols-[1.15fr_0.85fr] lg:items-center">
                        <div className="space-y-6">
                            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--color-primary-300)] bg-white/70 px-4 py-2 text-sm font-medium text-[var(--color-brown-400)] backdrop-blur">
                                <Sparkles className="h-4 w-4" />
                                {t("home.badge.trainer")}
                            </div>

                            <div className="space-y-4">
                                <h1 className="max-w-4xl text-balance text-4xl leading-[1.05] text-[var(--color-text-primary)] sm:text-5xl lg:text-7xl">
                                    한국어 발음,
                                    <br />
                                    더 정확하게.
                                    <br />더 자신 있게.
                                </h1>
                                <p className="font-pretendard max-w-2xl text-base leading-7 text-[var(--color-text-secondary)] sm:text-lg">
                                    듣고, 말하고, AI로 분석받고, 다시 복습하는 발음 학습 흐름을 한 번에 경험해 보세요.
                                </p>
                            </div>

                            <div className="flex flex-col gap-3 sm:flex-row">
                                <Button asChild size="lg" className="h-12 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]">
                                    <Link href="/speech">
                                        발음 검색하기
                                        <ArrowRight className="h-4 w-4" />
                                    </Link>
                                </Button>
                            </div>
                        </div>

                        <div className="relative">
                            <div className="absolute -left-6 top-8 h-32 w-32 rounded-full bg-[var(--color-primary-400)]/35 blur-3xl" />
                            <div className="absolute bottom-6 right-0 h-40 w-40 rounded-full bg-[var(--color-brown-200)]/30 blur-3xl" />
                            <div className="absolute -right-4 -top-10 z-10 rotate-[-10deg] p-3 sm:-right-6 sm:-top-12">
                                <Image
                                    src="/mascot/밤톨.png"
                                    alt="밤톨 마스코트"
                                    width={128}
                                    height={128}
                                    className="h-24 w-24 drop-shadow-[0_10px_20px_rgba(111,45,23,0.2)] sm:h-32 sm:w-32"
                                    priority
                                />
                            </div>

                            <div className="relative overflow-hidden rounded-[32px] border border-white/60 bg-white/75 p-5 shadow-[0_24px_80px_rgba(91,58,41,0.14)] backdrop-blur">
                                <div className="mb-4 flex items-center justify-between">
                                    <div>
                                        <p className="text-xl font-bold text-[var(--color-text-primary)]">AI 발음 코치</p>
                                    </div>
                                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                                        <Stars className="h-6 w-6" />
                                    </div>
                                </div>

                                <div className="grid gap-4">
                                    <Card className="border-0 bg-[linear-gradient(135deg,#fff9ec_0%,#ffffff_100%)] shadow-none">
                                        <CardHeader className="gap-2">
                                            <CardTitle className="text-xl text-[var(--color-text-primary)]">듣고</CardTitle>
                                            <CardDescription className="font-pretendard leading-6 text-[var(--color-text-secondary)]">표준 발음으로 먼저 귀를 열어요.</CardDescription>
                                        </CardHeader>
                                    </Card>

                                    <Card className="border-0 bg-[linear-gradient(135deg,#f8efe4_0%,#ffffff_100%)] shadow-none">
                                        <CardHeader className="gap-2">
                                            <CardTitle className="text-xl text-[var(--color-text-primary)]">말하고</CardTitle>
                                            <CardDescription className="font-pretendard leading-6 text-[var(--color-text-secondary)]">녹음으로 내 발음을 남겨요.</CardDescription>
                                        </CardHeader>
                                    </Card>

                                    <Card className="border-0 bg-[linear-gradient(135deg,#fff2cf_0%,#ffffff_100%)] shadow-none">
                                        <CardHeader className="gap-2">
                                            <CardTitle className="text-xl text-[var(--color-text-primary)]">교정받아요</CardTitle>
                                            <CardDescription className="font-pretendard leading-6 text-[var(--color-text-secondary)]">AI가 틀린 소리를 짚어 줘요.</CardDescription>
                                        </CardHeader>
                                    </Card>
                                </div>
                            </div>
                        </div>
                    </div>
                </Section>

                <Section className="bg-[linear-gradient(180deg,#fff7e8_0%,#fffaf3_100%)]">
                    <div className="grid w-full gap-6 lg:grid-cols-[0.92fr_1.08fr] lg:items-center">
                        <div className="space-y-5">
                            <div className="inline-flex items-center gap-2 rounded-full bg-[var(--color-primary-100)] px-4 py-2 text-sm font-medium text-[var(--color-brown-400)]">
                                <Waves className="h-4 w-4" />
                                {t("home.badge.analysis")}
                            </div>
                            <div className="space-y-4">
                                <h2 className="text-balance text-3xl leading-tight text-[var(--color-text-primary)] sm:text-4xl lg:text-5xl">
                                    발음 분석은
                                    <br />
                                    복잡하지 않아야 하니까
                                </h2>
                                <p className="font-pretendard max-w-xl text-base leading-7 text-[var(--color-text-secondary)] sm:text-lg">
                                    듣기, 녹음, AI 분석까지 한 흐름으로 이어져 처음 온 사용자도 바로 따라갈 수 있어요.
                                </p>
                            </div>
                        </div>

                        <div className="grid gap-4 md:grid-cols-3">
                            {analysisFlow.map((item) => (
                                <Card
                                    key={item.title}
                                    className="overflow-hidden border-[var(--color-border)] bg-[linear-gradient(180deg,#ffffff_0%,#fff8eb_100%)] shadow-[0_18px_40px_rgba(91,58,41,0.08)]"
                                >
                                    <CardHeader className="gap-4">
                                        <div className="flex h-14 w-14 items-center justify-center rounded-[20px] bg-[var(--color-brown-500)] text-[var(--color-primary-100)] shadow-sm">
                                            <item.icon className="h-6 w-6" />
                                        </div>
                                        <div className="space-y-2">
                                            <p className="text-sm font-medium uppercase tracking-[0.16em] text-[var(--color-brown-300)]">{t(item.labelKey)}</p>
                                            <CardTitle className="text-2xl leading-tight text-[var(--color-text-primary)]">{item.title}</CardTitle>
                                        </div>
                                    </CardHeader>
                                    <CardContent>
                                        <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{item.description}</p>
                                    </CardContent>
                                </Card>
                            ))}
                        </div>
                    </div>
                </Section>

                <Section className="bg-[radial-gradient(circle_at_20%_20%,rgba(255,209,102,0.18),transparent_24%),linear-gradient(180deg,#fffaf3_0%,#f6eee0_100%)]">
                    <div className="grid w-full gap-6 lg:grid-cols-[1.05fr_0.95fr] lg:items-center">
                        <div className="relative overflow-hidden rounded-[36px] border border-[var(--color-border)] bg-[var(--color-brown-500)] p-6 text-[var(--color-primary-100)] shadow-[0_24px_80px_rgba(91,58,41,0.18)] sm:p-8">
                            <div className="absolute right-0 top-0 h-44 w-44 rounded-full bg-white/10 blur-3xl" />
                            <div className="relative space-y-5">
                                <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-4 py-2 text-sm font-medium text-[var(--color-primary-100)]">
                                    <BookMarked className="h-4 w-4" />
                                    {t("home.badge.reviewNote")}
                                </div>
                                <h2 className="text-balance text-3xl leading-tight sm:text-4xl lg:text-5xl">틀린 발음은 흘려보내지 않고, 다시 꺼내 봐요</h2>
                                <p className="font-pretendard max-w-xl text-base leading-7 text-[var(--color-primary-200)] sm:text-lg">
                                    오답노트는 약한 소리를 반복해서 학습하게 해 주는 가장 현실적인 복습 도구예요.
                                </p>
                            </div>
                        </div>

                        <div className="grid gap-4">
                            {reviewPoints.map((point, index) => (
                                <Card key={point} className="border-[var(--color-border)] bg-white/90 shadow-[0_16px_36px_rgba(91,58,41,0.08)] backdrop-blur">
                                    <CardHeader className="flex-row items-center gap-4 space-y-0">
                                        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[var(--color-primary-100)] text-lg font-bold text-[var(--color-brown-500)]">
                                            0{index + 1}
                                        </div>
                                        <CardDescription className="font-pretendard text-base leading-7 text-[var(--color-text-secondary)]">{point}</CardDescription>
                                    </CardHeader>
                                </Card>
                            ))}
                        </div>
                    </div>
                </Section>

                <Section className="bg-[radial-gradient(circle_at_center,rgba(255,216,107,0.35),transparent_30%),linear-gradient(180deg,#fffaf3_0%,#fff0c9_100%)]">
                    <div className="w-full">
                        <div className="mx-auto max-w-4xl overflow-hidden rounded-[40px] border border-white/60 bg-white/80 p-6 text-center shadow-[0_30px_100px_rgba(91,58,41,0.16)] backdrop-blur sm:p-10">
                            <div className="space-y-5">
                                <h2 className="text-balance text-3xl leading-tight text-[var(--color-text-primary)] sm:text-4xl lg:text-5xl">
                                    지금 시작하면,
                                    <br />
                                    발음 연습이 더 선명해집니다
                                </h2>
                                <p className="font-pretendard mx-auto max-w-2xl text-base leading-7 text-[var(--color-text-secondary)] sm:text-lg">
                                    검색으로 바로 시작하고, 저장한 오답을 다시 복습하며 발음을 더 정확하게 다듬어 보세요.
                                </p>
                            </div>

                            {/*
                             * 추천 문장 미리보기 — 홈 진입 사용자가 어떤 문장으로 시작할지
                             * 즉시 감을 잡도록 2개만 노출. 클릭 시 ``/speech?q=<text>``로 이동,
                             * SpeechPage의 auto-search useEffect가 그대로 처리한다 (P1.6 drill 흐름).
                             */}
                            {PREVIEW_SENTENCES.length > 0 && (
                                <div className="mt-8 grid gap-3 sm:grid-cols-2">
                                    {PREVIEW_SENTENCES.map((sentence) => (
                                        <Link
                                            key={sentence.text}
                                            href={`/speech?q=${encodeURIComponent(sentence.text)}`}
                                            className="group flex items-center gap-3 rounded-2xl border border-[var(--color-border)] bg-white px-4 py-3 text-left transition hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-100)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]"
                                        >
                                            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                                                <Sparkles className="h-4 w-4" />
                                            </span>
                                            <p className="font-pretendard flex-1 text-sm font-semibold leading-6 text-[var(--color-text-primary)]">
                                                {sentence.text}
                                            </p>
                                            <ArrowRight className="h-4 w-4 shrink-0 text-[var(--color-text-secondary)] transition group-hover:translate-x-0.5 group-hover:text-[var(--color-brown-500)]" aria-hidden="true" />
                                        </Link>
                                    ))}
                                </div>
                            )}

                            <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-center">
                                <Button asChild size="lg" className="h-12 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]">
                                    <Link href="/speech">
                                        더 많은 추천 문장 보기
                                        <ArrowRight className="ml-1.5 h-4 w-4" />
                                    </Link>
                                </Button>
                                <Button
                                    asChild
                                    size="lg"
                                    variant="outline"
                                    className="h-12 rounded-full border-[var(--color-brown-200)] bg-white px-6 text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
                                >
                                    <Link href="/speech/bookmarks">오답노트 이동</Link>
                                </Button>
                            </div>
                        </div>
                    </div>
                </Section>
            </main>
        </div>
    );
}

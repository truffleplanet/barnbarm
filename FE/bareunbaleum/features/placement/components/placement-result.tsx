"use client";

import Link from "next/link";
import { ArrowRight, MessageCircle, RotateCcw, Sparkles, Target, Trophy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { PlacementResult } from "@/features/placement/types/placement";

interface PlacementResultProps {
    result: PlacementResult;
    onRetake?: () => void;
}

const LEVEL_LABEL: Record<PlacementResult["level"], string> = {
    BEGINNER: "초급",
    INTERMEDIATE: "중급",
    ADVANCED: "고급",
};

const LEVEL_BLURB: Record<PlacementResult["level"], string> = {
    BEGINNER: "발음의 기본기를 더 다지면 좋아요. 짧은 문장 위주의 연습으로 시작해요.",
    INTERMEDIATE: "일상 회화는 충분히 가능해요. 음운 변동과 격식 어휘를 다듬어 볼게요.",
    ADVANCED: "이미 자신감 있게 말할 수 있어요. 한자어와 복문 발음을 더 정교하게 다듬어요.",
};

/**
 * P3.15 — placement test 결과 화면.
 *
 * 산출된 레벨 + 약점 TOP 3 + 추천 카테고리 + 다음 행동(CTA) 을 한 화면에 노출.
 * CTA 두 개:
 *   - 발음 검색 시작 → /speech (모든 사용자에게 안전한 출발점)
 *   - 회화 시작 → /conversation (추천 카테고리 선택지로)
 *
 * 비고: 마이페이지에서도 동일 결과를 다시 볼 수 있다 (PlacementSummaryCard 분리 가능).
 */
export function PlacementResultPanel({ result, onRetake }: PlacementResultProps) {
    const { level, weakSignatures, recommendedStartCategory } = result;

    return (
        <div className="mx-auto flex max-w-3xl flex-col gap-6">
            {/* 헤더 — 레벨 강조 */}
            <Card className="border-[var(--color-border)] bg-[linear-gradient(135deg,#fff9ec_0%,#ffffff_100%)] shadow-[0_24px_60px_rgba(91,58,41,0.10)]">
                <CardHeader className="gap-4 text-center">
                    <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                        <Trophy className="h-6 w-6" />
                    </div>
                    <div className="space-y-2">
                        <p className="text-sm font-medium uppercase tracking-[0.16em] text-[var(--color-brown-300)]">
                            진단 결과
                        </p>
                        <CardTitle className="text-3xl text-[var(--color-text-primary)]">
                            {LEVEL_LABEL[level]} 레벨
                        </CardTitle>
                        <CardDescription className="font-pretendard mx-auto max-w-lg text-base leading-7 text-[var(--color-text-secondary)]">
                            {LEVEL_BLURB[level]}
                        </CardDescription>
                    </div>
                </CardHeader>
            </Card>

            {/* 약점 TOP 3 */}
            <Card className="border-[var(--color-border)] bg-white shadow-[0_16px_36px_rgba(91,58,41,0.08)]">
                <CardHeader className="gap-2 flex-row items-center space-y-0">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                        <Target className="h-5 w-5" />
                    </div>
                    <div className="ml-3">
                        <CardTitle className="text-lg text-[var(--color-text-primary)]">
                            집중해서 다듬을 약점
                        </CardTitle>
                        <CardDescription>자주 어려워한 발음 패턴을 모았어요.</CardDescription>
                    </div>
                </CardHeader>
                <CardContent>
                    {weakSignatures.length === 0 ? (
                        <p className="rounded-2xl bg-[var(--color-primary-100)]/40 p-4 text-sm text-[var(--color-text-primary)]">
                            특별히 약한 음운 패턴은 발견되지 않았어요. 충분히 잘하고 있어요!
                        </p>
                    ) : (
                        <ul className="grid gap-3 sm:grid-cols-3">
                            {weakSignatures.map((sig, idx) => (
                                <li
                                    key={sig.l1Signature}
                                    className="flex flex-col gap-2 rounded-2xl border border-[var(--color-border)] bg-[#fffdf5] p-4"
                                >
                                    <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-[var(--color-brown-500)] text-xs font-bold text-[var(--color-primary-100)]">
                                        {idx + 1}
                                    </span>
                                    <p className="font-pretendard text-base font-semibold text-[var(--color-text-primary)]">
                                        {sig.label}
                                    </p>
                                </li>
                            ))}
                        </ul>
                    )}
                </CardContent>
            </Card>

            {/* 추천 시작 카테고리 + CTA */}
            <Card className="border-[var(--color-border)] bg-[linear-gradient(135deg,#f8efe4_0%,#ffffff_100%)] shadow-[0_16px_36px_rgba(91,58,41,0.08)]">
                <CardHeader className="gap-2 flex-row items-center space-y-0">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--color-brown-500)] text-[var(--color-primary-100)]">
                        <Sparkles className="h-5 w-5" />
                    </div>
                    <div className="ml-3">
                        <CardTitle className="text-lg text-[var(--color-text-primary)]">
                            추천 시작 회화 카테고리
                        </CardTitle>
                        <CardDescription>
                            <span className="font-pretendard font-semibold text-[var(--color-brown-500)]">
                                {recommendedStartCategory}
                            </span>{" "}
                            카테고리부터 시작해 보세요.
                        </CardDescription>
                    </div>
                </CardHeader>
                <CardContent className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
                    <Button
                        asChild
                        size="lg"
                        className="h-12 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                    >
                        <Link href="/conversation">
                            <MessageCircle className="mr-1.5 h-4 w-4" />
                            회화 시작하기
                        </Link>
                    </Button>
                    <Button
                        asChild
                        size="lg"
                        variant="outline"
                        className="h-12 rounded-full border-[var(--color-border)] bg-white px-6"
                    >
                        <Link href="/speech">
                            발음 검색하기
                            <ArrowRight className="ml-1.5 h-4 w-4" />
                        </Link>
                    </Button>
                    {onRetake && (
                        <Button
                            size="lg"
                            variant="outline"
                            onClick={onRetake}
                            className="h-12 rounded-full border-[var(--color-border)] bg-white px-6 text-[var(--color-text-secondary)]"
                        >
                            <RotateCcw className="mr-1.5 h-4 w-4" />
                            다시 진단 받기
                        </Button>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}

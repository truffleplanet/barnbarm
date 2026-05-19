"use client";

import { ArrowRight, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface PlacementIntroProps {
    totalSteps: number;
    onStart: () => void;
    onSkip?: () => void;
}

/**
 * P3.15 — placement test 인트로 카드.
 *
 * "왜 이 진단을 하는지" + "몇 문장인지" + "결과로 무엇을 받는지" 를 한 카드로
 * 압축해서 첫 진입 학습자가 시작 버튼을 부담 없이 누를 수 있도록 한다.
 */
export function PlacementIntro({ totalSteps, onStart, onSkip }: PlacementIntroProps) {
    return (
        <Card className="mx-auto max-w-2xl border-[var(--color-border)] bg-white/95 shadow-[0_24px_60px_rgba(91,58,41,0.10)]">
            <CardHeader className="gap-4 text-center">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                    <Sparkles className="h-6 w-6" />
                </div>
                <CardTitle className="text-2xl text-[var(--color-text-primary)]">
                    맞춤 학습을 위한 첫 진단
                </CardTitle>
                <CardDescription className="font-pretendard text-base leading-7 text-[var(--color-text-secondary)]">
                    {totalSteps}개의 문장을 읽으면, 학습자 레벨과 약점을 파악해 알맞은 학습 시작점을 추천해 드려요.
                </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4 pt-2">
                <ul className="grid gap-3 rounded-2xl bg-[var(--color-primary-100)]/40 p-4 text-sm text-[var(--color-text-primary)]">
                    <li className="flex items-start gap-3">
                        <span className="mt-1 inline-block h-1.5 w-1.5 rounded-full bg-[var(--color-brown-400)]" />
                        <span>표준 발음을 듣고, 한 문장씩 직접 녹음해요.</span>
                    </li>
                    <li className="flex items-start gap-3">
                        <span className="mt-1 inline-block h-1.5 w-1.5 rounded-full bg-[var(--color-brown-400)]" />
                        <span>AI 가 발음의 정확도와 약한 음운 패턴을 진단해요.</span>
                    </li>
                    <li className="flex items-start gap-3">
                        <span className="mt-1 inline-block h-1.5 w-1.5 rounded-full bg-[var(--color-brown-400)]" />
                        <span>완료 후 레벨 + 추천 회화 카테고리 + 약점 TOP 3 을 받아요.</span>
                    </li>
                </ul>

                <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
                    <Button
                        onClick={onStart}
                        size="lg"
                        className="h-12 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                    >
                        진단 시작하기
                        <ArrowRight className="ml-1.5 h-4 w-4" />
                    </Button>
                    {onSkip && (
                        <Button
                            onClick={onSkip}
                            size="lg"
                            variant="outline"
                            className="h-12 rounded-full border-[var(--color-border)] bg-white px-6"
                        >
                            나중에 할게요
                        </Button>
                    )}
                </div>
            </CardContent>
        </Card>
    );
}

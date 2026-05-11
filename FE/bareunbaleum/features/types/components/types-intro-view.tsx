"use client";

import { ArrowLeft } from "lucide-react";

import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";

interface PronunciationTypeItem {
    label: string;
    description: string;
    examples: string[];
}

interface TypesIntroViewProps {
    selectedType: PronunciationTypeItem;
    onBack: () => void;
    onStartPractice: () => void | Promise<void>;
    isLoading?: boolean;
}

export function TypesIntroView({ selectedType, onBack, onStartPractice, isLoading = false }: TypesIntroViewProps) {
    return (
        <section className="mx-auto max-w-4xl space-y-6 py-6">
            <div className="flex items-center gap-3">
                <Button variant="ghost" size="icon" onClick={onBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                    <ArrowLeft className="h-5 w-5" />
                </Button>
                <span className="rounded-full bg-[var(--color-primary-300)] px-4 py-2 text-sm font-bold text-[var(--color-brown-500)]">{selectedType.label}</span>
            </div>

            <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-primary-100)] p-8">
                <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 유형 소개</p>
                <h1 className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{selectedType.label}</h1>
                <p className="mt-5 text-lg leading-8 text-[var(--color-text-primary)] font-pretendard font-bold">{selectedType.description}</p>
                <p className="mt-4 text-base text-[var(--color-text-secondary)] font-pretendard font-bold">예시: {selectedType.examples.join(", ")}</p>
                <div className="mt-8 flex justify-end">
                    <Button
                        onClick={() => void onStartPractice()}
                        disabled={isLoading}
                        className="rounded-2xl bg-[var(--color-primary-400)] px-8 py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                        {isLoading ? "불러오는 중..." : "연습 시작하기"}
                    </Button>
                </div>
            </div>
        </section>
    );
}

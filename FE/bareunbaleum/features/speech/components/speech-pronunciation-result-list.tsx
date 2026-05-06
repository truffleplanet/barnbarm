"use client";

import { useMemo, useState } from "react";

import { cn } from "@/lib/utils";
import { PronunciationResultDetailDialog } from "@/features/speech/components/speech-pronunciation-result-detail-dialog";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";

interface PronunciationResultListProps {
    results: PronunciationResultItem[];
    className?: string;
}

export function PronunciationResultList({ results, className }: PronunciationResultListProps) {
    const [selectedItem, setSelectedItem] = useState<PronunciationResultItem | null>(null);
    const hasIncorrect = useMemo(() => results.some((item) => !item.isCorrect), [results]);

    return (
        <>
            <div className={cn("flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5", className)}>
                <div className="space-y-6">
                    <div className="flex items-start justify-between gap-3">
                        <div className="font-pretendard text-2xl font-bold leading-10">
                            {results.map((item, index) => (
                                <button
                                    key={`${item.userPronunciation}-${index}`}
                                    type="button"
                                    onClick={() => {
                                        if (!item.isCorrect) setSelectedItem(item);
                                    }}
                                    aria-disabled={item.isCorrect}
                                    className={cn(
                                        "rounded-lg px-1 py-0.5 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]",
                                        item.isCorrect
                                            ? "cursor-default text-[var(--color-text-primary)]"
                                            : "cursor-pointer text-[var(--color-error)] underline decoration-wavy underline-offset-4 hover:bg-[var(--color-primary-100)]",
                                    )}
                                >
                                    {item.userPronunciation}
                                </button>
                            ))}
                        </div>
                    </div>
                </div>
            </div>

            <PronunciationResultDetailDialog
                item={selectedItem}
                open={selectedItem !== null}
                onOpenChange={(open) => {
                    if (!open) setSelectedItem(null);
                }}
            />
        </>
    );
}

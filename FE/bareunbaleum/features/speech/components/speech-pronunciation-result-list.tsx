"use client";

import { useState } from "react";
import { RefreshCw, SkipForward } from "lucide-react";

import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { PronunciationResultDetailDialog } from "@/features/speech/components/speech-pronunciation-result-detail-dialog";
import type { DrillPair, PronunciationResultItem } from "@/features/speech/types/pronunciation-result";

interface PronunciationResultListProps {
    results: PronunciationResultItem[];
    /** Utterance-level drill recommendations — passed through to the detail dialog. */
    drills?: DrillPair[];
    className?: string;
    /** 발음 재시도 콜백 — notice가 reading_performance일 때 CTA에 전달 */
    onRetry?: () => void;
    /**
     * 결과 건너뛰기 콜백 — 빈 결과일 때 "넘어가기" CTA에 사용.
     * 제공되지 않으면 버튼이 표시되지 않는다.
     */
    onSkip?: () => void;
    /**
     * Object URL of the learner's recorded audio. Forwarded to the detail
     * dialog's A/B compare card. Null/undefined when no recording is
     * available (e.g. result rendered from cached drill drilldown).
     */
    recordedAudioUrl?: string | null;
    /** P2.11 — retry 모드의 직전 시도 발음. dialog 비교 뷰에 전달. */
    previousUserPronunciation?: string | null;
    /** P2.11 — 누적 시도 횟수. dialog 비교 헤더에 전달. */
    attemptCount?: number | null;
}

export function PronunciationResultList({ results, drills, className, onRetry, onSkip, recordedAudioUrl, previousUserPronunciation, attemptCount }: PronunciationResultListProps) {
    const [selectedItem, setSelectedItem] = useState<PronunciationResultItem | null>(null);
    const isEmpty = results.length === 0;

    // 결과가 0건인 경우: "연습 필요" / 아이콘 안내 대신 중립 메시지와 재녹음 CTA 표시
    if (isEmpty) {
        return (
            <div className={cn("flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5", className)}>
                <div className="flex flex-col items-center gap-4 py-4 text-center">
                    <p className="text-sm font-semibold text-[var(--color-text-primary)]">추가 분석이 필요한 발화입니다</p>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                        발화가 충분히 인식되지 않았어요. 또렷하게 다시 한 번 녹음해 보세요.
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                        {onRetry && (
                            <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={onRetry}
                                className="border-[var(--color-border)] bg-white text-[var(--color-brown-400)] hover:bg-[var(--color-primary-100)]"
                            >
                                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                                다시 녹음하기
                            </Button>
                        )}
                        {onSkip && (
                            <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                onClick={onSkip}
                                className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
                            >
                                <SkipForward className="mr-1.5 h-3.5 w-3.5" />
                                넘어가기
                            </Button>
                        )}
                    </div>
                </div>
            </div>
        );
    }

    return (
        <>
            <div className={cn("flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5", className)}>
                <div className="space-y-6">
                    <div>
                        {/* 음절 단위 버튼 목록 */}
                        <div className="font-pretendard flex flex-wrap items-end gap-1 text-2xl font-bold leading-10">
                            {results.map((item, index) => (
                                <button
                                    key={`${item.standardPronunciation}-${index}`}
                                    type="button"
                                    onClick={() => setSelectedItem(item)}
                                    className={cn(
                                        "rounded-lg px-1 py-0.5 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]",
                                        item.isCorrect
                                            ? "cursor-pointer text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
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
                drills={drills}
                recordedAudioUrl={recordedAudioUrl}
                previousUserPronunciation={previousUserPronunciation}
                attemptCount={attemptCount}
                onOpenChange={(open) => {
                    if (!open) setSelectedItem(null);
                }}
                onRetry={onRetry}
            />
        </>
    );
}

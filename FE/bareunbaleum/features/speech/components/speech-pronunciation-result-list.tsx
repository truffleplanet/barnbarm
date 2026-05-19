"use client";

import { useMemo, useState } from "react";
import { TriangleAlert, AlertCircle, Lightbulb, RefreshCw, SkipForward } from "lucide-react";

import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { PronunciationResultDetailDialog } from "@/features/speech/components/speech-pronunciation-result-detail-dialog";
import type { DrillPair, PronunciationResultItem, ReadingPerformanceNotice } from "@/features/speech/types/pronunciation-result";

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

/** notice 유형별 아이콘 컴포넌트 반환 */
function NoticeIcon({ notice }: { notice: ReadingPerformanceNotice }) {
    if (notice.type === "reading_performance") {
        return <TriangleAlert className="h-3 w-3 text-amber-500" />;
    }
    if (notice.type === "audio_off_script") {
        return <AlertCircle className="h-3 w-3 text-red-500" />;
    }
    return <Lightbulb className="h-3 w-3 text-blue-500" />;
}

/** notice가 있는 음절 버튼 위에 표시되는 작은 배지 */
function NoticeBadge({ notice }: { notice: ReadingPerformanceNotice }) {
    const colorClass =
        notice.type === "reading_performance"
            ? "bg-amber-50 border-amber-200 text-amber-600"
            : notice.type === "audio_off_script"
              ? "bg-red-50 border-red-200 text-red-600"
              : "bg-blue-50 border-blue-200 text-blue-600";

    return (
        <span
            className={cn(
                "inline-flex items-center gap-0.5 rounded-full border px-1.5 py-0.5 text-[10px] font-medium leading-none",
                colorClass,
            )}
            title={notice.message}
        >
            <NoticeIcon notice={notice} />
            {notice.type === "reading_performance" ? "재시도" : notice.type === "audio_off_script" ? "확인필요" : "안내"}
        </span>
    );
}

export function PronunciationResultList({ results, drills, className, onRetry, onSkip, recordedAudioUrl, previousUserPronunciation, attemptCount }: PronunciationResultListProps) {
    const [selectedItem, setSelectedItem] = useState<PronunciationResultItem | null>(null);
    const hasIncorrect = useMemo(() => results.some((item) => !item.isCorrect), [results]);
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
                    <div className="flex items-start justify-between gap-3">
                        {/* 음절 단위 버튼 목록 */}
                        <div className="font-pretendard flex flex-wrap gap-1 text-2xl font-bold leading-10">
                            {results.map((item, index) => (
                                <span key={`${item.standardPronunciation}-${index}`} className="relative inline-flex flex-col items-center">
                                    {/* notice 배지 — 음절 버튼 위에 표시 */}
                                    {item.notice && (
                                        <span className="mb-0.5">
                                            <NoticeBadge notice={item.notice} />
                                        </span>
                                    )}
                                    <button
                                        type="button"
                                        onClick={() => setSelectedItem(item)}
                                        className={cn(
                                            "rounded-lg px-1 py-0.5 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]",
                                            item.isCorrect
                                                ? "cursor-pointer text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
                                                : "cursor-pointer text-[var(--color-error)] underline decoration-wavy underline-offset-4 hover:bg-[var(--color-primary-100)]",
                                        )}
                                    >
                                        {/* 화면에 보이는 텍스트: recognizedText 있으면 우선, 없으면 userPronunciation */}
                                        {item.userPronunciation}
                                    </button>
                                </span>
                            ))}
                        </div>

                        {/* 전체 결과 요약 배지 — 결과가 있을 때만 표시 */}
                        {hasIncorrect ? (
                            <span className="mt-1 shrink-0 rounded-full bg-[var(--color-error)]/10 px-2.5 py-1 text-xs font-medium text-[var(--color-error)]">
                                연습 필요
                            </span>
                        ) : (
                            <span className="mt-1 shrink-0 rounded-full bg-[var(--color-success)]/10 px-2.5 py-1 text-xs font-medium text-[var(--color-success)]">
                                정확해요
                            </span>
                        )}
                    </div>

                    {/* notice 안내 텍스트 — 결과가 있고 notice 있는 단어가 있을 때만 표시 */}
                    {results.some((r) => r.notice) && (
                        <p className="text-xs text-[var(--color-text-secondary)]">
                            아이콘이 표시된 단어를 눌러 상세 안내를 확인해 보세요.
                        </p>
                    )}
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

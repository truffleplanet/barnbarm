"use client";

import { useMemo, useState } from "react";
import { TriangleAlert, AlertCircle, Lightbulb } from "lucide-react";

import { cn } from "@/lib/utils";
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

export function PronunciationResultList({ results, drills, className, onRetry, recordedAudioUrl, previousUserPronunciation, attemptCount }: PronunciationResultListProps) {
    const [selectedItem, setSelectedItem] = useState<PronunciationResultItem | null>(null);
    const hasIncorrect = useMemo(() => results.some((item) => !item.isCorrect), [results]);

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

                        {/* 전체 결과 요약 배지 */}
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

                    {/* notice 안내 텍스트 — 하단에 한 줄로 요약 */}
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

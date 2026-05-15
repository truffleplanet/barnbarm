"use client";

import { useEffect, useState } from "react";
import { Lightbulb, TriangleAlert, X, RefreshCw, AlertCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { saveSpeechBookmark } from "@/features/speech/api/search-api";
import type { PhonemeResult, PronunciationFeedback, PronunciationResultItem, ReadingPerformanceNotice, SpeechBookmarkRequest } from "@/features/speech/types/pronunciation-result";
import { feedbackTypeToSeverity, getSeverityStyle } from "@/features/speech/utils/severity-style";
import type { NormalizedApiError } from "@/lib/api/types";
import { showErrorToast, showSuccessToast } from "@/lib/toast";
import { reportWarning } from "@/lib/reporter";

interface PronunciationResultDetailDialogProps {
    item: PronunciationResultItem | null;
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onRetry?: () => void;
}

function toBookmarkPayload(item: PronunciationResultItem): SpeechBookmarkRequest {
    return {
        original: item.original ?? "",
        standardPronunciation: item.standardPronunciation,
        userPronunciation: item.userPronunciation,
        feedback: item.feedback,
    };
}

function getErrorMessage(error: unknown) {
    if (typeof error === "object" && error !== null && "message" in error && typeof (error as NormalizedApiError).message === "string") {
        return (error as NormalizedApiError).message;
    }
    return "오답노트 저장에 실패했어요.";
}

// ─── notice 유형별 UI ────────────────────────────────────────────────────────

interface NoticeBlockProps {
    notice: ReadingPerformanceNotice;
    onRetry?: () => void;
}

function NoticeBlock({ notice, onRetry }: NoticeBlockProps) {
    if (notice.type === "reading_performance") {
        return (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
                <div className="mb-2 flex items-center gap-2 text-amber-600">
                    <TriangleAlert className="h-4 w-4 shrink-0" />
                    <span className="text-sm font-semibold">발음이 충분히 전달되지 않았어요</span>
                </div>
                <p className="mb-3 text-sm text-amber-700">또렷이 다시 한 번 읽어 보세요.</p>
                {onRetry && (
                    <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={onRetry}
                        className="border-amber-300 bg-white text-amber-700 hover:bg-amber-100"
                    >
                        <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                        다시 녹음하기
                    </Button>
                )}
            </div>
        );
    }

    if (notice.type === "audio_off_script") {
        return (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-4">
                <div className="mb-2 flex items-center gap-2 text-red-600">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span className="text-sm font-semibold">녹음 내용이 원문과 크게 달라요</span>
                </div>
                <p className="text-sm text-red-700">녹음을 확인해 주세요. 원문을 소리 내어 읽은 후 다시 시도해 보세요.</p>
            </div>
        );
    }

    // 기타 알 수 없는 notice.type → message 그대로 표시
    return (
        <div className="rounded-2xl border border-blue-200 bg-blue-50 p-4">
            <div className="flex items-start gap-2 text-blue-600">
                <Lightbulb className="mt-0.5 h-4 w-4 shrink-0" />
                <p className="text-sm">{notice.message}</p>
            </div>
        </div>
    );
}

// ─── phoneme 하이라이트 ───────────────────────────────────────────────────────

/**
 * phonemeResults 배열을 syllableIndex 순으로 정렬한 뒤,
 * 오답(isCorrect=false) 음소는 canonical(strikethrough 빨강) + realized(파랑) 쌍으로,
 * 정답 음소는 canonical만 일반 색으로 렌더한다.
 */
function PhonemeHighlightRow({ phonemeResults }: { phonemeResults: PhonemeResult[] }) {
    const sorted = [...phonemeResults].sort((a, b) => a.syllableIndex - b.syllableIndex);

    return (
        <div className="flex flex-wrap gap-1.5">
            {sorted.map((ph, i) => {
                if (ph.isCorrect) {
                    return (
                        <span key={i} className="font-pretendard rounded px-1.5 py-0.5 text-sm font-medium text-[var(--color-text-primary)]">
                            {ph.canonical}
                        </span>
                    );
                }
                return (
                    <span key={i} className="inline-flex flex-col items-center gap-0.5">
                        <span className="font-pretendard rounded bg-red-50 px-1.5 py-0.5 text-sm font-medium text-red-500 line-through decoration-red-400">
                            {ph.canonical}
                        </span>
                        {ph.realized !== null && (
                            <span className="font-pretendard rounded bg-blue-50 px-1.5 py-0.5 text-sm font-medium text-blue-600 underline underline-offset-2">
                                {ph.realized}
                            </span>
                        )}
                        {ph.realized === null && (
                            <span className="font-pretendard rounded bg-blue-50 px-1.5 py-0.5 text-xs text-blue-400">(생략)</span>
                        )}
                    </span>
                );
            })}
        </div>
    );
}

// ─── 피드백 항목 ──────────────────────────────────────────────────────────────

function FeedbackItem({ feedback, index }: { feedback: PronunciationFeedback; index: number }) {
    const severity = feedbackTypeToSeverity(feedback.type);
    const style = getSeverityStyle(severity);

    const IconComponent =
        style.iconName === "Lightbulb" ? Lightbulb
        : style.iconName === "TriangleAlert" ? TriangleAlert
        : X;

    return (
        <div className={`rounded-xl border p-3 ${style.bgColor} ${style.borderColor}`}>
            <div className={`mb-1 flex items-center gap-1.5 ${style.textColor}`}>
                <IconComponent className="h-3.5 w-3.5 shrink-0" />
                <p className={`font-pretendard text-sm font-bold ${style.textColor}`}>{feedback.type}</p>
            </div>
            <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{feedback.content}</p>
        </div>
    );
}

// ─── 메인 Dialog ──────────────────────────────────────────────────────────────

/** 알려진 notice.type 집합 */
const KNOWN_NOTICE_TYPES = new Set(["reading_performance", "audio_off_script"]);

export function PronunciationResultDetailDialog({ item, open, onOpenChange, onRetry }: PronunciationResultDetailDialogProps) {
    const [isSaving, setIsSaving] = useState(false);

    // 새 응답 필드 누락 / 미지 타입 추적 (WS3·WS4 호환 감시)
    useEffect(() => {
        if (!item || !open) return;

        const jobId = undefined; // dialog는 jobId 미보유 — 상위에서 prop으로 받을 경우 여기 추가

        if (!item.phonemeResults) {
            reportWarning("expected field missing", {
                context: "result-dialog",
                field: "phonemeResults",
                ...(jobId ? { jobId } : {}),
            });
        }

        if (!item.recognizedText) {
            reportWarning("expected field missing", {
                context: "result-dialog",
                field: "recognizedText",
                ...(jobId ? { jobId } : {}),
            });
        }

        if (item.notice && !KNOWN_NOTICE_TYPES.has(item.notice.type)) {
            reportWarning("unknown notice.type received", {
                context: "result-dialog",
                field: "notice.type",
                noticeType: item.notice.type,
                ...(jobId ? { jobId } : {}),
            });
        }
    }, [item, open]);

    const handleSave = async () => {
        if (!item || isSaving) return;

        try {
            setIsSaving(true);
            await saveSpeechBookmark(toBookmarkPayload(item));
            showSuccessToast("오답노트에 저장했어요.");
            onOpenChange(false);
        } catch (error) {
            showErrorToast(getErrorMessage(error));
        } finally {
            setIsSaving(false);
        }
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="border-[var(--color-border)] bg-[var(--color-surface)] sm:max-w-xl">
                <DialogHeader>
                    <DialogTitle className="text-xl text-[var(--color-text-primary)]">발음 상세 결과</DialogTitle>
                    <DialogDescription>내 발음과 표준 발음을 비교하고 피드백을 확인해 보세요.</DialogDescription>
                </DialogHeader>

                {item && (
                    <div className="space-y-5">
                        {/* notice 유형별 UI 분기 — 가장 먼저 표시 */}
                        {item.notice && (
                            <NoticeBlock notice={item.notice} onRetry={onRetry} />
                        )}

                        {/* 원문 */}
                        {item.original && (
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">원문</p>
                                <p className="font-pretendard text-2xl font-semibold text-[var(--color-text-primary)]">{item.original}</p>
                            </div>
                        )}

                        {/* 표준발음 / 내가 말한 것 3행 구조 */}
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                            {/* 표준 발음 */}
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">표준 발음</p>
                                <p className="font-pretendard text-2xl font-bold text-[var(--color-success)]">{item.standardPronunciation}</p>
                            </div>

                            {/* 내가 말한 것 (recognizedText 우선, 없으면 userPronunciation 폴백) */}
                            <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">내가 말한 것</p>
                                {item.recognizedText ? (
                                    <p className={`font-pretendard text-2xl font-bold ${item.isCorrect ? "text-[var(--color-text-primary)]" : "text-[var(--color-error)]"}`}>
                                        {item.recognizedText}
                                    </p>
                                ) : item.userPronunciation ? (
                                    <p className={`font-pretendard text-2xl font-bold ${item.isCorrect ? "text-[var(--color-text-primary)]" : "text-[var(--color-error)]"}`}>
                                        {item.userPronunciation}
                                    </p>
                                ) : (
                                    <p className="font-pretendard text-lg text-[var(--color-text-secondary)] opacity-60">(녹음을 분석할 수 없어요)</p>
                                )}
                            </div>
                        </div>

                        {/* phoneme-level 자모 하이라이트 */}
                        {item.phonemeResults && item.phonemeResults.length > 0 && (
                            <div className="rounded-2xl border border-[var(--color-border)] p-4">
                                <p className="mb-3 text-xs font-semibold text-[var(--color-text-secondary)]">음소 단위 비교</p>
                                <p className="mb-2 text-xs text-[var(--color-text-secondary)]">
                                    <span className="mr-3 text-red-500 line-through">목표 자모</span>
                                    <span className="text-blue-500 underline underline-offset-2">실현 자모</span>
                                </p>
                                <PhonemeHighlightRow phonemeResults={item.phonemeResults} />
                            </div>
                        )}

                        {/* 피드백 */}
                        <div className="rounded-2xl border border-[var(--color-border)] p-4">
                            <div className="mb-3 flex items-center justify-between gap-3">
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">피드백</p>
                                {!item.isCorrect && (
                                    <span className="rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white">연습 필요</span>
                                )}
                            </div>

                            {item.feedback.length > 0 ? (
                                <div className="space-y-3">
                                    {item.feedback.map((feedback, index) => (
                                        <FeedbackItem key={`${feedback.type}-${index}`} feedback={feedback} index={index} />
                                    ))}
                                </div>
                            ) : (
                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm text-[var(--color-text-secondary)]">
                                    좋아요. 별도 피드백 없이 표준 발음과 일치합니다.
                                </p>
                            )}
                        </div>

                        {/* 오답노트 저장 버튼 */}
                        <div>
                            <Button
                                type="button"
                                onClick={handleSave}
                                disabled={isSaving}
                                className="h-13 w-full rounded-2xl !bg-[#e8c552] px-6 text-lg !text-[#5b3a29] hover:!bg-[#dfbb46] disabled:cursor-not-allowed disabled:opacity-70"
                            >
                                {isSaving ? "저장 중..." : "내 오답노트에 저장하기"}
                            </Button>
                        </div>
                    </div>
                )}
            </DialogContent>
        </Dialog>
    );
}

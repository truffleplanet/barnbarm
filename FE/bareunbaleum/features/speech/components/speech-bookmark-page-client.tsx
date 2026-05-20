"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, CalendarDays, ChevronDown, ChevronUp, RefreshCw, RotateCcw, Trash2 } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";
import {
    Empty,
    EmptyDescription,
    EmptyHeader,
    EmptyTitle,
} from "@/components/ui/empty";
import {
    AlertDialog,
    AlertDialogAction,
    AlertDialogCancel,
    AlertDialogContent,
    AlertDialogDescription,
    AlertDialogFooter,
    AlertDialogHeader,
    AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { deleteSpeechBookmark, getSpeechBookmarks } from "@/features/speech/api/search-api";
import type { PronunciationFeedback, SpeechBookmarkItem } from "@/features/speech/types/pronunciation-result";
import { setBookmarkRetrySnapshot } from "@/features/speech/utils/bookmark-retry-cache";
import { FEEDBACK_DISPLAY_LIMIT, sortFeedbackBySeverity } from "@/features/speech/utils/feedback-display";
import { isAuthRequiredError } from "@/lib/api/client";
import type { NormalizedApiError } from "@/lib/api/types";
import { AUTH_CHANGE_EVENT, getAccessToken } from "@/lib/auth/token-store";
import { showErrorToast, showSuccessToast } from "@/lib/toast";

function formatSavedDate(value: string) {
    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return value;
    }

    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");

    return `${year}.${month}.${day}`;
}

function getErrorMessage(error: unknown, fallback: string) {
    if (typeof error === "object" && error !== null && "message" in error && typeof (error as NormalizedApiError).message === "string") {
        return (error as NormalizedApiError).message;
    }

    return fallback;
}

/**
 * 오답노트 카드의 피드백 목록 — dialog와 동일하게 severity Top-N(=2) cap +
 * "더 보기" 토글. 카드 디자인 톤(회색 칩 + warning bg)에 맞춰 별도 렌더.
 */
function BookmarkFeedbackList({ bookmarkId, feedback }: { bookmarkId: number; feedback: PronunciationFeedback[] }) {
    const [isExpanded, setIsExpanded] = useState(false);
    const sorted = useMemo(() => sortFeedbackBySeverity(feedback), [feedback]);

    const overflowCount = Math.max(0, sorted.length - FEEDBACK_DISPLAY_LIMIT);
    const visibleItems = isExpanded ? sorted : sorted.slice(0, FEEDBACK_DISPLAY_LIMIT);
    const hasOverflow = overflowCount > 0;

    return (
        <div className="space-y-3">
            {visibleItems.map((feedbackItem, index) => (
                <div key={`${bookmarkId}-${feedbackItem.type}-${index}`} className="rounded-xl bg-[var(--color-warning)]/10 p-3">
                    <span className="mb-2 inline-flex rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-[var(--color-brown-500)]">
                        {feedbackItem.type}
                    </span>
                    <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">
                        {feedbackItem.content}
                    </p>
                </div>
            ))}
            {hasOverflow && (
                <button
                    type="button"
                    onClick={() => setIsExpanded((cur) => !cur)}
                    className="inline-flex items-center gap-1 text-sm text-[var(--color-brown-400)] underline underline-offset-2 transition hover:text-[var(--color-brown-500)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] rounded-sm"
                    aria-expanded={isExpanded}
                >
                    {isExpanded ? (
                        <>
                            <ChevronUp className="h-3.5 w-3.5" />
                            접기
                        </>
                    ) : (
                        <>
                            <ChevronDown className="h-3.5 w-3.5" />
                            더 보기 (+{overflowCount})
                        </>
                    )}
                </button>
            )}
        </div>
    );
}

function BookmarkCardSkeleton() {
    return (
        <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-6">
            <div className="space-y-5">
                <div className="flex items-center justify-between gap-4">
                    <Skeleton className="h-5 w-28 rounded-full bg-[var(--color-primary-200)]" />
                    <Skeleton className="h-9 w-20 rounded-2xl bg-[var(--color-primary-200)]" />
                </div>
                <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                    <Skeleton className="mb-3 h-3 w-12 bg-[var(--color-primary-200)]" />
                    <Skeleton className="h-8 w-3/4 bg-[var(--color-primary-200)]" />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                        <Skeleton className="mb-3 h-3 w-20 bg-[var(--color-primary-200)]" />
                        <Skeleton className="h-8 w-2/3 bg-[var(--color-primary-200)]" />
                    </div>
                    <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                        <Skeleton className="mb-3 h-3 w-20 bg-[var(--color-primary-200)]" />
                        <Skeleton className="h-8 w-2/3 bg-[var(--color-primary-200)]" />
                    </div>
                </div>
                <div className="rounded-2xl border border-[var(--color-border)] p-4">
                    <Skeleton className="mb-3 h-4 w-24 bg-[var(--color-primary-200)]" />
                    <Skeleton className="mb-2 h-20 w-full rounded-xl bg-[var(--color-primary-100)]" />
                    <Skeleton className="h-20 w-full rounded-xl bg-[var(--color-primary-100)]" />
                </div>
            </div>
        </div>
    );
}

export default function SpeechBookmarkPageClient() {
    const router = useRouter();

    const handleBack = useCallback(() => {
        if (typeof window !== "undefined" && window.history.length > 1) {
            router.back();
        } else {
            router.push("/mypage");
        }
    }, [router]);

    const [bookmarks, setBookmarks] = useState<SpeechBookmarkItem[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [isRefreshing, setIsRefreshing] = useState(false);
    const [error, setError] = useState("");
    const [deleteTargetId, setDeleteTargetId] = useState<number | null>(null);
    const [deletingId, setDeletingId] = useState<number | null>(null);
    // Track-P — 비로그인 사용자가 직접 /speech/bookmarks 진입 시 글로벌 dialog
    // 와 별개로 페이지 내에 명확한 hero 가 필요. mypage 와 동일 패턴.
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

    /**
     * "다시 풀기" 진입점.
     * 1. sessionStorage 에 북마크 snapshot 적재 (이전 발음 배너용)
     * 2. /speech?q=<original>&from_bookmark=<id> 로 이동 — speech-page-client
     *    의 useSearchParams effect가 q를 받아 검색 흐름을 자동 트리거한다.
     */
    const handleRetryBookmark = useCallback((bookmark: SpeechBookmarkItem) => {
        const original = bookmark.original?.trim();
        if (!original) {
            showErrorToast("원문이 비어 있어 다시 풀 수 없어요.");
            return;
        }
        setBookmarkRetrySnapshot(bookmark);
        const params = new URLSearchParams({
            q: original,
            from_bookmark: String(bookmark.id),
        });
        router.push(`/speech?${params.toString()}`);
    }, [router]);

    const loadBookmarks = useCallback(async (options?: { silent?: boolean }) => {
        const silent = options?.silent ?? false;

        if (silent) {
            setIsRefreshing(true);
        } else {
            setIsLoading(true);
        }

        setError("");

        try {
            const response = await getSpeechBookmarks();
            setBookmarks(response.result);
        } catch (loadError) {
            // Track-P — 비로그인/세션만료는 페이지 내 error banner 대신 hero 분기.
            if (isAuthRequiredError(loadError)) {
                setError("");
                return;
            }
            setError(getErrorMessage(loadError, "오답노트를 불러오지 못했어요."));
        } finally {
            if (silent) {
                setIsRefreshing(false);
            } else {
                setIsLoading(false);
            }
        }
    }, []);

    useEffect(() => {
        // 로그인 상태일 때만 API 호출 — 비로그인은 hero 노출 후 종료.
        if (isAuthed === true) {
            void loadBookmarks();
        } else if (isAuthed === false) {
            setIsLoading(false);
        }
    }, [isAuthed, loadBookmarks]);

    const handleDelete = async () => {
        if (deleteTargetId === null) return;

        try {
            setDeletingId(deleteTargetId);
            await deleteSpeechBookmark(deleteTargetId);
            setBookmarks((current) => current.filter((item) => item.id !== deleteTargetId));
            showSuccessToast("오답노트를 삭제했어요.");
            setDeleteTargetId(null);
        } catch (deleteError) {
            // Track-P — auth required 케이스는 글로벌 listener 가 처리.
            if (isAuthRequiredError(deleteError)) {
                setDeleteTargetId(null);
                return;
            }
            showErrorToast(getErrorMessage(deleteError, "오답노트를 삭제하지 못했어요."));
        } finally {
            setDeletingId(null);
        }
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-4xl px-4 py-8 sm:py-10">
                <section className="space-y-6">
                    <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={handleBack}
                        className="-ml-2 h-9 w-fit rounded-2xl px-2 text-[var(--color-text-secondary)] hover:bg-[var(--color-primary-100)] hover:text-[var(--color-text-primary)]"
                    >
                        <ArrowLeft className="h-4 w-4" />
                        뒤로
                    </Button>
                    <div className="space-y-2">
                        <h1 className="text-3xl font-bold text-[var(--color-text-primary)] sm:text-[2rem]">오답노트</h1>
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                            <p className="text-sm leading-6 text-[var(--color-text-secondary)] sm:text-base">
                                저장한 발음 피드백을 다시 확인해 보세요.
                            </p>
                            {!isLoading && !error && bookmarks.length > 0 ? (
                                <Button
                                    type="button"
                                    variant="ghost"
                                    onClick={() => void loadBookmarks({ silent: true })}
                                    disabled={isRefreshing}
                                    className="h-9 self-start rounded-2xl px-3 text-[var(--color-text-secondary)] hover:bg-[var(--color-primary-100)] hover:text-[var(--color-text-primary)] sm:self-auto"
                                >
                                    <RefreshCw className={isRefreshing ? "animate-spin" : ""} />
                                    새로고침
                                </Button>
                            ) : null}
                        </div>
                    </div>

                    {isAuthed === false ? (
                        <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-10">
                            <p className="text-xl font-bold text-[var(--color-text-primary)] sm:text-2xl">오답노트를 보려면 로그인하세요.</p>
                            <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-[var(--color-text-secondary)] sm:text-base">
                                로그인하면 발음 검색에서 저장한 피드백을 이곳에서 다시 풀 수 있어요.
                            </p>
                            <div className="mt-6 flex justify-center">
                                <Button
                                    type="button"
                                    onClick={() => router.push("/?login=1")}
                                    className="h-11 rounded-full bg-[var(--color-brown-500)] px-6 text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]"
                                >
                                    로그인하기
                                </Button>
                            </div>
                        </div>
                    ) : isLoading ? (
                        <div className="space-y-4">
                            <div className="flex items-center gap-2 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-3 text-sm text-[var(--color-text-secondary)]">
                                <Spinner className="size-4 text-[var(--color-brown-400)]" />
                                오답노트를 불러오는 중이에요.
                            </div>
                            <BookmarkCardSkeleton />
                            <BookmarkCardSkeleton />
                        </div>
                    ) : error ? (
                        <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center shadow-[0_14px_34px_rgba(91,58,41,0.05)]">
                            <p className="text-lg font-bold text-[var(--color-text-primary)]">오답노트를 불러오지 못했어요.</p>
                            <p className="mt-2 text-sm leading-6 text-[var(--color-text-secondary)]">잠시 후 다시 시도해 주세요.</p>
                            <p className="mt-3 text-xs text-[var(--color-text-secondary)]">{error}</p>
                            <Button
                                type="button"
                                variant="outline"
                                onClick={() => void loadBookmarks()}
                                className="mt-5 rounded-2xl border-[var(--color-border)] bg-white text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
                            >
                                다시 시도
                            </Button>
                        </div>
                    ) : bookmarks.length === 0 ? (
                        <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-6">
                            <Empty className="rounded-[22px] border-[var(--color-border)] bg-[var(--color-primary-100)] py-12">
                                <EmptyHeader>
                                    <EmptyTitle className="text-[var(--color-text-primary)]">저장된 오답노트가 없어요.</EmptyTitle>
                                    <EmptyDescription className="text-[var(--color-text-secondary)]">
                                        발음 분석 결과에서 필요한 피드백을 저장하면 이곳에서 다시 확인할 수 있어요.
                                    </EmptyDescription>
                                </EmptyHeader>
                            </Empty>
                        </div>
                    ) : (
                        <div className="space-y-4">
                            {bookmarks.map((bookmark) => (
                                <article
                                    key={bookmark.id}
                                    className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-6"
                                >
                                    <div className="space-y-5">
                                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                                            <div className="inline-flex items-center gap-2 text-sm text-[var(--color-text-secondary)]">
                                                <CalendarDays className="h-4 w-4 text-[var(--color-brown-300)]" />
                                                <span>저장 날짜 {formatSavedDate(bookmark.createdAt)}</span>
                                            </div>

                                            <div className="flex flex-row items-center gap-2 self-start sm:self-auto">
                                                <Button
                                                    type="button"
                                                    variant="outline"
                                                    onClick={() => handleRetryBookmark(bookmark)}
                                                    className="h-9 rounded-2xl border-[var(--color-brown-300)] bg-white px-3 text-[var(--color-brown-500)] hover:bg-[var(--color-primary-100)] hover:text-[var(--color-brown-500)]"
                                                >
                                                    <RotateCcw className="h-4 w-4" />
                                                    다시 풀기
                                                </Button>
                                                <Button
                                                    type="button"
                                                    variant="ghost"
                                                    onClick={() => setDeleteTargetId(bookmark.id)}
                                                    disabled={deletingId !== null}
                                                    className="h-9 rounded-2xl px-3 text-[var(--color-text-secondary)] hover:bg-[#fff0f0] hover:text-[var(--color-error)]"
                                                >
                                                    <Trash2 className="h-4 w-4" />
                                                    삭제
                                                </Button>
                                            </div>
                                        </div>

                                        <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                            <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">원문</p>
                                            <p className="font-pretendard text-2xl font-semibold text-[var(--color-text-primary)]">
                                                {bookmark.original}
                                            </p>
                                        </div>

                                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                                            <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">사용자 발음</p>
                                                <p className="font-pretendard text-2xl font-bold text-[var(--color-error)]">
                                                    {bookmark.userPronunciation}
                                                </p>
                                            </div>

                                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">표준 발음</p>
                                                <p className="font-pretendard text-2xl font-bold text-[var(--color-success)]">
                                                    {bookmark.standardPronunciation}
                                                </p>
                                            </div>
                                        </div>

                                        <div className="rounded-2xl border border-[var(--color-border)] p-4">
                                            <div className="mb-3 flex items-center justify-between gap-3">
                                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">피드백</p>
                                                <span className="rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white">
                                                    {bookmark.feedback.length}개
                                                </span>
                                            </div>

                                            {bookmark.feedback.length > 0 ? (
                                                <BookmarkFeedbackList bookmarkId={bookmark.id} feedback={bookmark.feedback} />
                                            ) : (
                                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                                                    저장된 피드백이 없어요.
                                                </p>
                                            )}
                                        </div>
                                    </div>
                                </article>
                            ))}

                            <AlertDialog open={deleteTargetId !== null} onOpenChange={(open) => { if (!open) setDeleteTargetId(null); }}>
                                <AlertDialogContent className="border-[var(--color-border)] bg-[var(--color-surface)] sm:max-w-md">
                                    <AlertDialogHeader>
                                        <AlertDialogTitle className="text-[var(--color-text-primary)]">오답노트를 삭제할까요?</AlertDialogTitle>
                                        <AlertDialogDescription className="leading-6 text-[var(--color-text-secondary)]">
                                            저장한 피드백이 목록에서 사라져요. 삭제 후에는 되돌릴 수 없어요.
                                        </AlertDialogDescription>
                                    </AlertDialogHeader>
                                    <AlertDialogFooter>
                                        <AlertDialogCancel className="rounded-2xl border-[var(--color-border)] bg-white text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]">
                                            취소
                                        </AlertDialogCancel>
                                        <AlertDialogAction
                                            onClick={(event) => {
                                                event.preventDefault();
                                                void handleDelete();
                                            }}
                                            disabled={deletingId !== null}
                                            className="rounded-2xl border-0 bg-[var(--color-error)] text-white hover:bg-[var(--color-error)]/90"
                                        >
                                            {deletingId !== null ? "삭제 중..." : "삭제"}
                                        </AlertDialogAction>
                                    </AlertDialogFooter>
                                </AlertDialogContent>
                            </AlertDialog>
                        </div>
                    )}
                </section>
            </main>
        </div>
    );
}

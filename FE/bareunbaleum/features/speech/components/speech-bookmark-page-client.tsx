"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarDays, RefreshCw, Trash2 } from "lucide-react";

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
import type { SpeechBookmarkItem } from "@/features/speech/types/pronunciation-result";
import type { NormalizedApiError } from "@/lib/api/types";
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
    const [bookmarks, setBookmarks] = useState<SpeechBookmarkItem[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [isRefreshing, setIsRefreshing] = useState(false);
    const [error, setError] = useState("");
    const [deleteTargetId, setDeleteTargetId] = useState<number | null>(null);
    const [deletingId, setDeletingId] = useState<number | null>(null);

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
        void loadBookmarks();
    }, [loadBookmarks]);

    const handleDelete = async () => {
        if (deleteTargetId === null) return;

        try {
            setDeletingId(deleteTargetId);
            await deleteSpeechBookmark(deleteTargetId);
            setBookmarks((current) => current.filter((item) => item.id !== deleteTargetId));
            showSuccessToast("오답노트를 삭제했어요.");
            setDeleteTargetId(null);
        } catch (deleteError) {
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

                    {isLoading ? (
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
                            {bookmarks.map((bookmark) => {
                                const isDeleting = deletingId === bookmark.id;

                                return (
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

                                                <Button
                                                    type="button"
                                                    variant="ghost"
                                                    onClick={() => setDeleteTargetId(bookmark.id)}
                                                    className="h-9 self-start rounded-2xl px-3 text-[var(--color-text-secondary)] hover:bg-[#fff0f0] hover:text-[var(--color-error)] sm:self-auto"
                                                >
                                                    <Trash2 className="h-4 w-4" />
                                                    삭제
                                                </Button>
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
                                                    <div className="space-y-3">
                                                        {bookmark.feedback.map((feedback, index) => (
                                                            <div key={`${bookmark.id}-${feedback.type}-${index}`} className="rounded-xl bg-[var(--color-warning)]/10 p-3">
                                                                <span className="mb-2 inline-flex rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-[var(--color-brown-500)]">
                                                                    {feedback.type}
                                                                </span>
                                                                <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">
                                                                    {feedback.content}
                                                                </p>
                                                            </div>
                                                        ))}
                                                    </div>
                                                ) : (
                                                    <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                                                        저장된 피드백이 없어요.
                                                    </p>
                                                )}
                                            </div>
                                        </div>

                                        <AlertDialog open={deleteTargetId === bookmark.id} onOpenChange={(open) => setDeleteTargetId(open ? bookmark.id : null)}>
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
                                                        disabled={isDeleting}
                                                        className="rounded-2xl border-0 bg-[var(--color-error)] text-white hover:bg-[var(--color-error)]/90"
                                                    >
                                                        {isDeleting ? "삭제 중..." : "삭제"}
                                                    </AlertDialogAction>
                                                </AlertDialogFooter>
                                            </AlertDialogContent>
                                        </AlertDialog>
                                    </article>
                                );
                            })}
                        </div>
                    )}
                </section>
            </main>
        </div>
    );
}

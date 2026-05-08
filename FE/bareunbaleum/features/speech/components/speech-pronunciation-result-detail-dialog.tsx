"use client";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";

interface PronunciationResultDetailDialogProps {
    item: PronunciationResultItem | null;
    open: boolean;
    onOpenChange: (open: boolean) => void;
}

export function PronunciationResultDetailDialog({ item, open, onOpenChange }: PronunciationResultDetailDialogProps) {
    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="border-[var(--color-border)] bg-[var(--color-surface)] sm:max-w-xl">
                <DialogHeader>
                    <DialogTitle className="text-xl text-[var(--color-text-primary)]">발음 상세 결과</DialogTitle>
                    <DialogDescription>내 발음과 표준 발음을 비교하고 피드백을 확인해 보세요.</DialogDescription>
                </DialogHeader>

                {item && (
                    <div className="space-y-5">
                        {item.original && (
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">원문</p>
                                <p className="font-pretendard text-2xl font-semibold text-[var(--color-text-primary)]">{item.original}</p>
                            </div>
                        )}

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                            <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">내 발음</p>
                                <p className={item.isCorrect ? "font-pretendard text-2xl font-bold text-[var(--color-text-primary)]" : "font-pretendard text-2xl font-bold text-[var(--color-error)]"}>
                                    {item.userPronunciation}
                                </p>
                            </div>
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">표준 발음</p>
                                <p className="font-pretendard text-2xl font-bold text-[var(--color-success)]">{item.standardPronunciation}</p>
                            </div>
                        </div>

                        <div className="rounded-2xl border border-[var(--color-border)] p-4">
                            <div className="mb-3 flex items-center justify-between gap-3">
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">피드백</p>
                                <span className="rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white">연습 필요</span>
                            </div>

                            {item.feedback.length > 0 ? (
                                <div className="space-y-3">
                                    {item.feedback.map((feedback, index) => (
                                        <div key={`${feedback.type}-${index}`} className="rounded-xl bg-[var(--color-warning)]/10 p-3">
                                            <p className="font-pretendard mb-1 text-md font-bold text-[var(--color-brown-500)]">{feedback.type}</p>
                                            <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{feedback.content}</p>
                                        </div>
                                    ))}
                                </div>
                            ) : (
                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm text-[var(--color-text-secondary)]">좋아요! 별도 피드백 없이 표준 발음과 일치합니다.</p>
                            )}
                        </div>

                        <div>
                            <Button type="button" className="h-13 w-full rounded-2xl !bg-[#e8c552] px-6 text-lg !text-[#5b3a29] hover:!bg-[#dfbb46]">
                                내 오답노트에 저장하기
                            </Button>
                        </div>
                    </div>
                )}
            </DialogContent>
        </Dialog>
    );
}

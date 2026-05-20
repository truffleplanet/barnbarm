"use client";

import type { RefObject } from "react";
import { ArrowUp, X } from "lucide-react";

import { Button } from "@/components/ui/button";

interface SpeechSelectionPanelProps {
    currentText: string;
    originalText: string;
    isDragApplied: boolean;
    dragSelectedText: string;
    searchTextRef: RefObject<HTMLParagraphElement | null>;
    onTextSelect: () => void;
    onClearSelectedText: () => void;
    onAnalyzeSelectedText: () => void;
}

export function SpeechSelectionPanel({
    currentText,
    originalText,
    isDragApplied,
    dragSelectedText,
    searchTextRef,
    onTextSelect,
    onClearSelectedText,
    onAnalyzeSelectedText,
}: SpeechSelectionPanelProps) {
    const displayText = isDragApplied ? originalText : currentText;
    const activeSelection = dragSelectedText || (isDragApplied ? currentText : "");
    const hasSelection = Boolean(dragSelectedText) || isDragApplied;

    return (
        <div className="space-y-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            {isDragApplied && (
                <span className="text-xs font-medium text-[var(--color-text-secondary)]">원문</span>
            )}
            <p
                ref={searchTextRef}
                onMouseUp={onTextSelect}
                onTouchEnd={onTextSelect}
                className="font-pretendard select-text text-xl font-bold text-[var(--color-text-primary)] selection:bg-[var(--color-primary-300)] selection:text-[var(--color-brown-500)]"
            >
                {displayText}
            </p>

            <div className="space-y-3 rounded-xl bg-gradient-to-r from-[#f8fbf2] to-[#eef5df] p-3 shadow-[0_6px_20px_rgba(154,170,120,0.18)]">
                <div className="flex items-center justify-between gap-3">
                    <span className="inline-flex items-center rounded-full bg-[#9cab6f] px-2.5 py-1 text-xs font-semibold text-white">
                        {dragSelectedText ? "선택 중" : isDragApplied ? "분석 구간" : "선택 없음"}
                    </span>
                    <span className="inline-flex h-8 items-center px-2.5 text-xs font-semibold text-[#5f6f46]">
                        {hasSelection ? `${activeSelection.length}자` : "0자 선택됨"}
                    </span>
                </div>

                <div
                    className={`font-pretendard min-h-12 rounded-lg bg-white px-3 py-2 text-lg font-bold text-[#4f5f38] ${
                        hasSelection ? "border-2 border-dashed border-[#9cab6f]" : "border border-[#d7e2bf]"
                    }`}
                >
                    <p>{activeSelection || "문장에서 연습하고 싶은 부분을 드래그해서 선택해보세요."}</p>

                    <div className="mt-3 flex items-center justify-end gap-2">
                        {dragSelectedText && (
                            <Button
                                type="button"
                                variant="ghost"
                                size="icon-sm"
                                onClick={onClearSelectedText}
                                aria-label="선택 텍스트 지우기"
                                title="선택 텍스트 지우기"
                                className="text-[#6c7d50] hover:bg-[#eef5df] hover:text-[#4f5f38]"
                            >
                                <X className="h-4 w-4" />
                            </Button>
                        )}
                        <Button
                            type="button"
                            size="icon-sm"
                            onClick={onAnalyzeSelectedText}
                            disabled={!dragSelectedText}
                            className={`shadow-md transition ${
                                dragSelectedText ? "bg-[#879a5f] text-white ring-2 ring-[#dfe8ca] motion-safe:animate-pulse hover:bg-[#73874f]" : "bg-[#cddbb0] text-white"
                            } disabled:opacity-60`}
                        >
                            <ArrowUp className="h-4 w-4" />
                        </Button>
                    </div>
                </div>
            </div>
        </div>
    );
}

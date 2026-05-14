"use client";

import { Button } from "@/components/ui/button";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";

interface SpeechGuidePanelProps {
    currentText: string;
    pronunciationText: string;
    isDragApplied: boolean;
    onListen: () => void;
}

export function SpeechGuidePanel({ currentText, pronunciationText, isDragApplied, onListen }: SpeechGuidePanelProps) {
    return (
        <div
            className={`flex flex-col rounded-2xl border bg-[var(--color-primary-100)] p-6 transition ${
                isDragApplied ? "border-[#9cab6f] ring-2 ring-[#dfe8ca] shadow-[0_0_0_3px_rgba(223,232,202,0.35)] motion-safe:animate-pulse" : "border-[var(--color-border)]"
            }`}
        >
            <div className="mb-4 flex h-12 items-center justify-between">
                <span className="text-sm font-medium text-[var(--color-text-secondary)]">표준 발음 가이드</span>

                <div className="flex items-center gap-1 rounded-full border border-[var(--color-border)] bg-[var(--color-surface)] p-1">
                    <Button type="button" variant="ghost" size="sm" onClick={onListen} className="h-8 rounded-full px-3 text-[var(--color-brown-400)] hover:text-[var(--color-brown-500)]">
                        가이드 듣기
                    </Button>
                    <SpeakerButton onClick={onListen} />
                </div>
            </div>

            <div className="flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
                <div className="space-y-6">
                    <div>
                        <h2 className="font-pretendard text-2xl font-bold text-[var(--color-text-primary)]">{pronunciationText}</h2>
                    </div>
                </div>
            </div>
        </div>
    );
}

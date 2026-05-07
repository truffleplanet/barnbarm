"use client";

import type { RefObject } from "react";
import { ArrowLeft } from "lucide-react";

import { Button } from "@/components/ui/button";
import { SpeechGuidePanel } from "@/features/speech/components/speech-guide-panel";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import { SpeechSelectionPanel } from "@/features/speech/components/speech-selection-panel";

interface SpeechResultViewProps {
    currentText: string;
    dragSelectedText: string;
    hasRecorded: boolean;
    isDragApplied: boolean;
    recordingState: "idle" | "recording" | "complete";
    searchTextRef: RefObject<HTMLParagraphElement | null>;
    onBack: () => void;
    onTextSelect: () => void;
    onClearSelectedText: () => void;
    onAnalyzeSelectedText: () => void;
    onGuideListen: () => void;
    onRecord: () => void;
}

export function SpeechResultView({
    currentText,
    dragSelectedText,
    hasRecorded,
    isDragApplied,
    recordingState,
    searchTextRef,
    onBack,
    onTextSelect,
    onClearSelectedText,
    onAnalyzeSelectedText,
    onGuideListen,
    onRecord,
}: SpeechResultViewProps) {
    return (
        <div className="space-y-6">
            <div className="flex items-center gap-4">
                <Button variant="ghost" size="icon" onClick={onBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                    <ArrowLeft className="h-5 w-5" />
                </Button>
                <span className="text-sm text-[var(--color-text-secondary)]">검색 결과와 발음 분석 가이드</span>
            </div>

            <SpeechSelectionPanel
                currentText={currentText}
                dragSelectedText={dragSelectedText}
                searchTextRef={searchTextRef}
                onTextSelect={onTextSelect}
                onClearSelectedText={onClearSelectedText}
                onAnalyzeSelectedText={onAnalyzeSelectedText}
            />

            <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <SpeechGuidePanel currentText={currentText} isDragApplied={isDragApplied} onListen={onGuideListen} />
                <SpeechRecordingPanel hasRecorded={hasRecorded} recordingState={recordingState} isDragApplied={isDragApplied} onRecord={onRecord} />
            </div>
        </div>
    );
}

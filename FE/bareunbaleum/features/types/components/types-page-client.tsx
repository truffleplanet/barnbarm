"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2 } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";
import { ProgressBar } from "@/features/pronunciation/components/progress-bar";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import { getPracticeItems } from "@/features/types/api/get-practice-items-api";
import { TypesCategoryView } from "@/features/types/components/types-category-view";
import { TypesIntroView } from "@/features/types/components/types-intro-view";
import { pronunciationTypes } from "@/features/types/data/types-pronunciation-data";
import type { PracticeItem, PracticeReview, PronunciationType, ScreenMode } from "@/features/types/types/types-learning";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";

export default function TypesPageClient() {
    const [mode, setMode] = useState<ScreenMode>("category");
    const [selectedType, setSelectedType] = useState<PronunciationType | null>(null);
    const [practiceItems, setPracticeItems] = useState<PracticeItem[]>([]);
    const [currentWordIndex, setCurrentWordIndex] = useState(0);
    const [review, setReview] = useState<PracticeReview | null>(null);
    const [isLoadingPractice, setIsLoadingPractice] = useState(false);
    const [practiceLoadError, setPracticeLoadError] = useState("");

    const currentPracticeWord = practiceItems[currentWordIndex];
    const introTimerRef = useRef<number | null>(null);
    const {
        hasRecorded,
        recordedAudioBlob,
        recordedAudioUrl,
        recordedDurationMs,
        recordedFileLabel,
        recordingElapsedMs,
        recordingError,
        recordingState,
        handleConfirmRecording,
        handleRecord,
        handleRetryRecording,
        resetRecorder,
    } = useAudioRecorder();

    useEffect(() => {
        return () => {
            if (introTimerRef.current) window.clearTimeout(introTimerRef.current);
            window.speechSynthesis?.cancel();
        };
    }, []);

    const resetLearningFlow = (nextMode: ScreenMode = "category") => {
        setMode(nextMode);
        setCurrentWordIndex(0);
        setReview(null);
        setPracticeLoadError("");
        resetRecorder();
    };

    const playPronunciation = (text: string) => {
        if (typeof window === "undefined" || !("speechSynthesis" in window)) return;

        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "ko-KR";
        utterance.rate = 0.85;
        window.speechSynthesis.speak(utterance);
    };

    const handleSelectType = (type: PronunciationType) => {
        setSelectedType(type);
        if (!type.available) return;
        setPracticeItems([]);
        resetLearningFlow("intro");
    };

    const handleBack = () => {
        if (mode === "intro") {
            setSelectedType(null);
            setPracticeItems([]);
            resetLearningFlow("category");
            return;
        }

        if (mode === "practice" || mode === "review") {
            setMode("intro");
            resetRecorder();
        }
    };

    const handleStartPractice = async () => {
        if (!selectedType) return;

        setIsLoadingPractice(true);
        setPracticeLoadError("");

        try {
            const items = await getPracticeItems(selectedType.id);

            if (items.length === 0) {
                setPracticeLoadError("연습할 발음 데이터가 아직 준비되지 않았어요.");
                return;
            }

            setPracticeItems(items);
            setCurrentWordIndex(0);
            setReview(null);
            resetRecorder();
            setMode("practice");
        } catch (error) {
            const normalizedError = error as { message?: string };
            setPracticeLoadError(normalizedError.message ?? "연습 데이터를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.");
        } finally {
            setIsLoadingPractice(false);
        }
    };

    const handleConfirmPracticeRecording = () => {
        if (!currentPracticeWord || !recordedAudioBlob) return;

        handleConfirmRecording();
        setReview({
            word: currentPracticeWord.word,
            correctPronunciation: currentPracticeWord.pronunciation,
        });
        setMode("review");
    };

    const handleNextWord = () => {
        if (currentWordIndex === practiceItems.length - 1) {
            setSelectedType(null);
            setPracticeItems([]);
            resetLearningFlow("category");
            return;
        }

        setCurrentWordIndex((prev) => prev + 1);
        setReview(null);
        resetRecorder();
        setMode("practice");
    };

    const handleRetryWord = () => {
        setReview(null);
        resetRecorder();
        setMode("practice");
    };

    const renderCategoryCards = () => {
        return <TypesCategoryView pronunciationTypes={pronunciationTypes} onSelectType={handleSelectType} />;
    };

    const renderIntro = () => {
        if (!selectedType) return null;

        return (
            <>
                <TypesIntroView selectedType={selectedType} onBack={handleBack} onStartPractice={handleStartPractice} isLoading={isLoadingPractice} />
                {practiceLoadError ? <p className="mt-4 text-center text-sm text-[var(--color-error)]">{practiceLoadError}</p> : null}
            </>
        );
    };

    const renderReview = () => {
        if (!review) return null;

        return (
            <section className="mx-auto max-w-5xl space-y-6 py-6">
                <ProgressBar current={currentWordIndex + 1} total={practiceItems.length} />

                <div className="rounded-[20px] bg-[var(--color-border)] px-6 py-8 text-center">
                    <p className="text-3xl font-bold text-[var(--color-text-primary)]">{review.word}</p>
                    <p className="mt-2 text-2xl font-bold text-[var(--color-text-primary)]">{review.correctPronunciation}</p>
                </div>

                <div className="grid gap-6 md:grid-cols-[0.9fr_1.1fr]">
                    <div className="flex flex-col items-center">
                        <div className="relative mb-6 rounded-[10px] bg-[var(--color-border)] px-8 py-4 text-center text-xl font-bold text-[var(--color-text-primary)]">
                            녹음 확인이 끝났어요!
                            <div className="absolute left-1/2 top-full h-0 w-0 -translate-x-1/2 border-x-[18px] border-t-[22px] border-x-transparent border-t-[var(--color-border)]" />
                        </div>
                        <Mascot mood="happy" size="lg" className="scale-125" />
                        <Button
                            onClick={handleRetryWord}
                            className="mt-6 rounded-2xl bg-[var(--color-brown-100)] px-6 py-5 text-sm font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                        >
                            다시 연습하기
                        </Button>
                    </div>

                    <div className="rounded-[28px] border border-[#efc8aa] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                        <div className="mb-4 flex items-center gap-3">
                            <CheckCircle2 className="h-8 w-8 text-[var(--color-brown-400)]" />
                            <div>
                                <p className="text-sm font-medium text-[#de8f66]">정답 발음 확인</p>
                                <p className="text-sm text-[var(--color-text-secondary)]">녹음 확인을 마쳤으니 올바른 발음을 다시 확인해 보세요.</p>
                            </div>
                        </div>

                        <div className="space-y-5">
                            <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-6 text-left">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">단어</p>
                                <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{review.word}</p>
                            </div>

                            <div className="rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6 text-left">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">정답 발음</p>
                                <p className="mt-3 text-2xl font-bold text-[var(--color-success)]">{review.correctPronunciation}</p>
                            </div>

                            <Button onClick={handleNextWord} className="w-full bg-[#ef966f] py-6 text-sm font-bold text-white hover:bg-[#e7855c]">
                                다음 단어
                            </Button>
                        </div>
                    </div>
                </div>
            </section>
        );
    };

    const renderPracticeExact = () => {
        if (!currentPracticeWord) return null;

        return (
            <section className="mx-auto max-w-5xl space-y-6 py-6">
                <div className="flex items-center gap-3">
                    <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-xl font-bold text-[var(--color-text-primary)]">유형별 발음 연습</h1>
                        <p className="text-sm text-[var(--color-text-secondary)]">{selectedType?.label}</p>
                    </div>
                </div>

                <ProgressBar current={currentWordIndex + 1} total={practiceItems.length} />

                <div className="grid min-h-[360px] gap-6 md:grid-cols-2">
                    <div className="flex flex-col rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-6">
                        <div className="mb-4 flex h-12 items-center justify-between">
                            <span className="text-sm font-medium text-[var(--color-text-secondary)]">가이드 듣기</span>

                            <div className="flex items-center gap-1 rounded-full border border-[var(--color-border)] bg-[var(--color-surface)] p-1">
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => playPronunciation(currentPracticeWord.word)}
                                    className="h-8 rounded-full px-3 text-[var(--color-brown-400)] hover:text-[var(--color-brown-500)]"
                                >
                                    발음 듣기
                                </Button>
                                <SpeakerButton onClick={() => playPronunciation(currentPracticeWord.word)} />
                            </div>
                        </div>

                        <div className="flex flex-1 flex-col justify-between rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
                            <div className="space-y-4 text-center">
                                <p className="text-sm font-medium tracking-[0.08em] text-[var(--color-text-secondary)]">연습 단어</p>
                                <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-8 shadow-[inset_0_1px_0_rgba(255,255,255,0.7)]">
                                    <h2 className="font-pretendard text-4xl font-extrabold text-[var(--color-text-primary)] sm:text-5xl">{currentPracticeWord.word}</h2>
                                    <p className="font-pretendard mt-3 text-2xl font-semibold text-[var(--color-brown-400)]">{currentPracticeWord.pronunciation}</p>
                                </div>
                            </div>

                            <div className="mt-8 flex justify-center">
                                <Mascot mood="encouraging" size="lg" className="scale-[1.15]" />
                            </div>
                        </div>
                    </div>

                    <SpeechRecordingPanel
                        hasRecorded={hasRecorded}
                        isEvaluating={false}
                        isShowingEvaluationComplete={false}
                        recordingState={recordingState}
                        isDragApplied={false}
                        evaluationStatusText=""
                        evaluationError=""
                        pronunciationResults={[]}
                        recordedAudioUrl={recordedAudioUrl}
                        recordedDurationMs={recordedDurationMs}
                        recordedFileLabel={recordedFileLabel}
                        recordingElapsedMs={recordingElapsedMs}
                        recordingError={recordingError}
                        onRecord={handleRecord}
                        onConfirmRecording={handleConfirmPracticeRecording}
                        onRetryRecording={handleRetryRecording}
                    />
                </div>
            </section>
        );
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />
            <main className="mx-auto max-w-6xl px-4 py-8">
                {mode === "category" && renderCategoryCards()}
                {mode === "intro" && renderIntro()}
                {mode === "practice" && renderPracticeExact()}
                {mode === "review" && renderReview()}
            </main>
        </div>
    );
}

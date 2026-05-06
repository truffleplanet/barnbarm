"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2 } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { ProgressBar } from "@/features/pronunciation/components/progress-bar";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";
import { TypesCategoryView } from "@/features/types/components/types-category-view";
import { TypesIntroView } from "@/features/types/components/types-intro-view";
import { liquidizationPractice, pronunciationTypes } from "@/features/types/data/types-pronunciation-data";
import type { PracticeReview, PronunciationType, ScreenMode } from "@/features/types/types/types-learning";

export default function TypesPageClient() {
    const [mode, setMode] = useState<ScreenMode>("category");
    const [selectedType, setSelectedType] = useState<PronunciationType | null>(null);
    const [currentWordIndex, setCurrentWordIndex] = useState(0);
    const [review, setReview] = useState<PracticeReview | null>(null);
    const [practiceRecordingState, setPracticeRecordingState] = useState<"idle" | "recording">("idle");

    const currentPracticeWord = liquidizationPractice[currentWordIndex];
    const introTimerRef = useRef<number | null>(null);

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
        setPracticeRecordingState("idle");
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
        resetLearningFlow("intro");
        setSelectedType(type);
    };

    const handleBack = () => {
        if (mode === "intro") {
            setSelectedType(null);
            setMode("category");
            return;
        }

        if (mode === "practice" || mode === "review") {
            setMode("intro");
            setPracticeRecordingState("idle");
        }
    };

    const handleStartPractice = () => {
        setCurrentWordIndex(0);
        setReview(null);
        setPracticeRecordingState("idle");
        setMode("practice");
    };

    const handlePracticeAttempt = () => {
        const item = currentPracticeWord;
        const isCorrect = currentWordIndex % 2 === 0 || currentWordIndex === liquidizationPractice.length - 1;

        if (practiceRecordingState === "idle") {
            setPracticeRecordingState("recording");
            return;
        }

        setPracticeRecordingState("idle");
        setReview({
            isCorrect,
            word: item.word,
            correctPronunciation: item.pronunciation,
            userPronunciation: item.userPronunciation,
            analysisText: item.analysisText,
            correction: item.correction,
        });
        setMode("review");
    };

    const handleNextWord = () => {
        if (currentWordIndex === liquidizationPractice.length - 1) {
            setSelectedType(null);
            setReview(null);
            setPracticeRecordingState("idle");
            setMode("category");
            return;
        }

        setCurrentWordIndex((prev) => prev + 1);
        setReview(null);
        setPracticeRecordingState("idle");
        setMode("practice");
    };

    const handleRetryWord = () => {
        setReview(null);
        setMode("practice");
    };

    const renderCategoryCards = () => {
        return <TypesCategoryView pronunciationTypes={pronunciationTypes} onSelectType={handleSelectType} />;
    };

    const renderIntro = () => {
        if (!selectedType) return null;

        return <TypesIntroView selectedType={selectedType} onBack={handleBack} onStartPractice={handleStartPractice} />;
    };

    const renderReview = () => {
        if (!review) return null;

        return (
            <section className="mx-auto max-w-5xl space-y-6 py-6">
                <ProgressBar current={currentWordIndex + 1} total={liquidizationPractice.length} />

                <div className="rounded-[20px] bg-[var(--color-border)] px-6 py-8 text-center">
                    <p className="text-3xl font-bold text-[var(--color-text-primary)]">{review.word}</p>
                    <p className="mt-2 text-2xl font-bold text-[var(--color-text-primary)]">{review.correctPronunciation}</p>
                </div>

                <div className="grid gap-6 md:grid-cols-[0.9fr_1.1fr]">
                    <div className="flex flex-col items-center">
                        <div className="relative mb-6 rounded-[10px] bg-[var(--color-border)] px-8 py-4 text-center text-xl font-bold text-[var(--color-text-primary)]">
                            {review.isCorrect ? "참 잘했어요~!" : "다시 해봐요!"}
                            <div className="absolute left-1/2 top-full h-0 w-0 -translate-x-1/2 border-x-[18px] border-t-[22px] border-x-transparent border-t-[var(--color-border)]" />
                        </div>
                        <Mascot mood={review.isCorrect ? "happy" : "sad"} size="lg" className="scale-125" />
                        {!review.isCorrect ? (
                            <Button
                                onClick={handleRetryWord}
                                className="mt-6 rounded-2xl bg-[var(--color-brown-100)] px-6 py-5 text-sm font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                            >
                                다시 해보기
                            </Button>
                        ) : null}
                    </div>

                    <div className="rounded-[28px] border border-[#efc8aa] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                        <div className="mb-4 flex items-center gap-3">
                            <CheckCircle2 className="h-8 w-8 text-[var(--color-brown-400)]" />
                            <div>
                                <p className="text-sm font-medium text-[#de8f66]">내 발음 분석 결과</p>
                                <p className="text-sm text-[var(--color-text-secondary)]">분석 완료</p>
                            </div>
                        </div>

                        <div className="space-y-5">
                            <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-6 text-left">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음:</p>
                                <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{review.userPronunciation}</p>
                            </div>

                            <div className="rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6 text-left">
                                <div className="flex items-center gap-2 text-xl font-bold">
                                    <span className="text-[var(--color-error)] line-through">{review.correction.original}</span>
                                    <span className="text-[var(--color-text-secondary)]">→</span>
                                    <span className="text-[var(--color-success)]">{review.correction.corrected}</span>
                                </div>
                                <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">{review.correction.explanation}</p>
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
        return (
            <section className="mx-auto max-w-5xl space-y-6 py-6">
                <div className="flex items-center gap-3">
                    <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-xl font-bold text-[var(--color-text-primary)]">유형별 발음 연습</h1>
                        <p className="text-sm text-[var(--color-text-secondary)]">유음화</p>
                    </div>
                </div>

                <ProgressBar current={currentWordIndex + 1} total={liquidizationPractice.length} />

                <div className="rounded-[20px] bg-[var(--color-border)] px-6 py-8 text-center">
                    <p className="text-3xl font-bold text-[var(--color-text-primary)]">{currentPracticeWord.word}</p>
                    <p className="mt-2 text-2xl font-bold text-[var(--color-text-primary)]">{currentPracticeWord.pronunciation}</p>
                </div>

                <div className="grid min-h-[360px] gap-6 md:grid-cols-2">
                    <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10">
                        <div className="rounded-[24px] bg-transparent px-4 py-2">
                            <Mascot mood="encouraging" size="lg" className="scale-[1.25]" />
                        </div>
                        <div className="mt-8 flex flex-col items-center gap-3">
                            <SpeakerButton
                                onClick={() => playPronunciation(currentPracticeWord.word)}
                                className="h-14 w-14 bg-[var(--color-brown-100)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                            />
                            <p className="text-sm font-medium text-[var(--color-text-secondary)]">가이드 듣기</p>
                        </div>
                    </div>

                    <div className="flex flex-col rounded-[28px] bg-white px-8 py-8">
                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음 분석 결과</p>

                        <div className="flex flex-1 flex-col items-center justify-center rounded-[24px] px-6 py-4 text-center">
                            <p className="mb-8 text-[var(--color-text-secondary)]">버튼을 눌러 녹음 시작</p>
                            <AudioVisualizer active={practiceRecordingState === "recording"} className="mb-6 max-w-md" />
                            <RecordButton
                                state={practiceRecordingState}
                                onClick={handlePracticeAttempt}
                                size="lg"
                                className="h-24 w-24 rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-300)]"
                            />
                            <p className="mt-8 text-sm text-[var(--color-text-secondary)]">마이크를 눌러 시작하세요</p>
                        </div>
                    </div>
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

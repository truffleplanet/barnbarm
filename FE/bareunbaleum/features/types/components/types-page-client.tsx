"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2 } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";
import { ProgressBar } from "@/features/pronunciation/components/progress-bar";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { getPracticeItems } from "@/features/types/api/get-practice-items-api";
import { pollPracticePronunciationRecord, requestPracticePronunciationRecord } from "@/features/types/api/pronunciation-records-api";
import { TypesCategoryView } from "@/features/types/components/types-category-view";
import { TypesIntroView } from "@/features/types/components/types-intro-view";
import { pronunciationTypes } from "@/features/types/data/types-pronunciation-data";
import type { PracticeReview, PronunciationType, ScreenMode } from "@/features/types/types/types-learning";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { isAuthRequiredError } from "@/lib/api/client";
import { useTTS } from "@/lib/tts/provider";

const FEEDBACK_TRANSITION_DELAY_MS = 2200;

export default function TypesPageClient() {
    const tts = useTTS();
    const [mode, setMode] = useState<ScreenMode>("category");
    const [selectedType, setSelectedType] = useState<PronunciationType | null>(null);
    const [practiceItems, setPracticeItems] = useState<Array<{ practiceId: number; word: string; pronunciation: string }>>([]);
    const [currentWordIndex, setCurrentWordIndex] = useState(0);
    const [review, setReview] = useState<PracticeReview | null>(null);
    const [isLoadingPractice, setIsLoadingPractice] = useState(false);
    const [practiceLoadError, setPracticeLoadError] = useState("");
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [isShowingEvaluationComplete, setIsShowingEvaluationComplete] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [pronunciationResults, setPronunciationResults] = useState<PronunciationResultItem[]>([]);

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
            tts.stop();
        };
    }, [tts]);

    const resetEvaluationState = () => {
        setIsEvaluating(false);
        setIsShowingEvaluationComplete(false);
        setEvaluationStatusText("");
        setEvaluationError("");
        setPronunciationResults([]);
    };

    const resetLearningFlow = (nextMode: ScreenMode = "category") => {
        setMode(nextMode);
        setCurrentWordIndex(0);
        setReview(null);
        setPracticeLoadError("");
        resetEvaluationState();
        resetRecorder();
    };

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "녹음한 발음을 분석하고 있어요.";
        if (status === "EVALUATING") return "유형별 발음 평가를 진행하고 있어요.";
        return "발음 평가를 요청하고 있어요.";
    };

    const normalizeEvaluationResult = (result: unknown, fallbackWord: string): { items: PronunciationResultItem[]; text: string } => {
        if (Array.isArray(result)) {
            return { items: result as PronunciationResultItem[], text: "" };
        }

        if (typeof result === "string") {
            return { items: [], text: result };
        }

        if (typeof result === "object" && result !== null) {
            const candidate = result as {
                userPronunciation?: string;
                standardPronunciation?: string;
                feedback?: PronunciationResultItem["feedback"];
                isCorrect?: boolean;
                message?: string;
                result?: string;
            };

            if (candidate.userPronunciation && candidate.standardPronunciation) {
                return {
                    items: [
                        {
                            original: fallbackWord,
                            userPronunciation: candidate.userPronunciation,
                            standardPronunciation: candidate.standardPronunciation,
                            isCorrect: candidate.isCorrect ?? false,
                            feedback: candidate.feedback ?? [],
                        },
                    ],
                    text: "",
                };
            }

            if (typeof candidate.result === "string") {
                return { items: [], text: candidate.result };
            }

            if (typeof candidate.message === "string") {
                return { items: [], text: candidate.message };
            }
        }

        return { items: [], text: "평가 결과를 불러왔지만 표시할 수 있는 형식이 아니에요." };
    };

    const playPronunciation = (text: string) => {
        void tts.speak(text);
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
            resetEvaluationState();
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
                setPracticeLoadError("연습할 단어를 아직 불러오지 못했어요.");
                return;
            }

            setPracticeItems(items);
            setCurrentWordIndex(0);
            setReview(null);
            resetEvaluationState();
            resetRecorder();
            setMode("practice");
        } catch (error) {
            if (isAuthRequiredError(error)) {
                setPracticeLoadError("");
                return;
            }
            const normalizedError = error as { message?: string };
            setPracticeLoadError(normalizedError.message ?? "연습 문제를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.");
        } finally {
            setIsLoadingPractice(false);
        }
    };

    const handleConfirmPracticeRecording = async () => {
        if (!currentPracticeWord) return;

        if (!recordedAudioBlob) {
            setEvaluationError("녹음 파일이 없어요. 다시 녹음해 주세요.");
            return;
        }

        setIsEvaluating(true);
        setIsShowingEvaluationComplete(false);
        setEvaluationError("");
        setEvaluationStatusText("발음 평가를 요청하고 있어요.");
        setPronunciationResults([]);

        try {
            const requestResponse = await requestPracticePronunciationRecord(
                currentPracticeWord.word,
                selectedType?.id ?? "TYPE",
                recordedAudioBlob,
                recordedFileLabel,
            );

            const finalResult = await pollPracticePronunciationRecord(requestResponse.result.jobId, {
                onProgress: (status) => {
                    setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });

            const normalized = normalizeEvaluationResult(finalResult, currentPracticeWord.word);

            setEvaluationStatusText("발음 평가가 완료됐어요.");
            setIsShowingEvaluationComplete(true);
            await new Promise((resolve) => window.setTimeout(resolve, FEEDBACK_TRANSITION_DELAY_MS));

            handleConfirmRecording();
            setPronunciationResults(normalized.items);
            setReview({
                word: currentPracticeWord.word,
                correctPronunciation: currentPracticeWord.pronunciation,
                userPronunciation: normalized.items[0]?.userPronunciation,
                resultText: normalized.text,
            });
            setMode("review");
            setIsShowingEvaluationComplete(false);
        } catch (error) {
            // Track-P — auth-required 는 글로벌 listener 가 dialog + toast 처리.
            if (isAuthRequiredError(error)) {
                setEvaluationError("");
                setIsShowingEvaluationComplete(false);
                return;
            }
            const normalizedError = error as { message?: string };
            setEvaluationError(normalizedError.message ?? "발음 평가 중 오류가 발생했어요. 다시 시도해 주세요.");
            setIsShowingEvaluationComplete(false);
        } finally {
            setIsEvaluating(false);
        }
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
        resetEvaluationState();
        resetRecorder();
        setMode("practice");
    };

    const handleRetryWord = () => {
        setReview(null);
        resetEvaluationState();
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

        const primaryResult = pronunciationResults[0];
        const feedbackCount = primaryResult?.feedback.length ?? 0;

        return (
            <section className="mx-auto max-w-4xl space-y-6 py-6">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <span className="text-sm text-[var(--color-text-secondary)]">{selectedType?.label} 발음 평가 결과</span>
                </div>

                <ProgressBar current={currentWordIndex + 1} total={practiceItems.length} />

                <article className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_14px_34px_rgba(91,58,41,0.05)] sm:p-6">
                    <div className="space-y-5">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                            <div className="flex items-center gap-3">
                                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--color-success)]/15 text-[var(--color-success)]">
                                    <CheckCircle2 className="h-6 w-6" />
                                </div>
                                <div>
                                    <p className="text-sm font-medium text-[#de8f66]">유형별 오답노트</p>
                                    <p className="text-sm text-[var(--color-text-secondary)]">오답 발음을 눌러서 상세 피드백을 확인할 수 있어요.</p>
                                </div>
                            </div>
                            <div className="inline-flex items-center gap-2 self-start rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white sm:self-auto">
                                {feedbackCount > 0 ? `${feedbackCount}개 피드백` : "평가 완료"}
                            </div>
                        </div>

                        <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                            <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">단어</p>
                            <p className="font-pretendard text-2xl font-semibold text-[var(--color-text-primary)]">{review.word}</p>
                        </div>

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                            <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">내 발음</p>
                                <p
                                    className={
                                        primaryResult
                                            ? primaryResult.isCorrect
                                                ? "font-pretendard text-2xl font-bold text-[var(--color-text-primary)]"
                                                : "font-pretendard text-2xl font-bold text-[var(--color-error)]"
                                            : "font-pretendard text-2xl font-bold text-[var(--color-text-primary)]"
                                    }
                                >
                                    {review.userPronunciation ?? "평가 결과를 불러오는 중이에요."}
                                </p>
                            </div>
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">정답 발음</p>
                                <p className="font-pretendard text-2xl font-bold text-[var(--color-success)]">{review.correctPronunciation}</p>
                            </div>
                        </div>

                        <div className="rounded-2xl border border-[var(--color-border)] p-4">
                            <div className="mb-3 flex items-center justify-between gap-3">
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">피드백</p>
                                <span className="rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white">
                                    {pronunciationResults.length > 0 ? `${pronunciationResults.length}개 항목` : "1개 항목"}
                                </span>
                            </div>

                            {pronunciationResults.length > 0 ? (
                                <div className="space-y-4">
                                    {pronunciationResults.map((item, index) => (
                                        <div key={`${item.userPronunciation}-${index}`} className="space-y-3">
                                            {item.feedback.length > 0 ? (
                                                item.feedback.map((feedback, feedbackIndex) => (
                                                    <div key={`${item.userPronunciation}-${feedback.type}-${feedbackIndex}`} className="rounded-xl bg-[var(--color-warning)]/10 p-3">
                                                        <span className="mb-2 inline-flex rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-[var(--color-brown-500)]">
                                                            {feedback.type}
                                                        </span>
                                                        <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{feedback.content}</p>
                                                    </div>
                                                ))
                                            ) : (
                                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                                                    추가로 표시할 상세 피드백이 없어요.
                                                </p>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            ) : review.resultText ? (
                                <div className="rounded-xl bg-[var(--color-warning)]/10 p-3">
                                    <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{review.resultText}</p>
                                </div>
                            ) : (
                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm leading-6 text-[var(--color-text-secondary)]">
                                    아직 표시할 상세 피드백이 없어요.
                                </p>
                            )}
                        </div>

                        <div className="flex flex-col gap-3 sm:flex-row">
                            <Button
                                onClick={handleRetryWord}
                                variant="outline"
                                className="flex-1 rounded-2xl border-[var(--color-border)] bg-white text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)]"
                            >
                                다시 연습하기
                            </Button>
                            <Button onClick={handleNextWord} className="flex-1 rounded-2xl bg-[#ef966f] text-sm font-bold text-white hover:bg-[#e7855c]">
                                다음 단어
                            </Button>
                        </div>
                    </div>
                </article>
            </section>
        );
    };

    const renderPractice = () => {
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
                            <span className="text-sm font-medium text-[var(--color-text-secondary)]">듣고 따라 말해보세요</span>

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
                                    <p className="mt-3 font-pretendard text-2xl font-semibold text-[var(--color-brown-400)]">{currentPracticeWord.pronunciation}</p>
                                </div>
                            </div>

                            <div className="mt-8 flex justify-center">
                                <div className="rounded-[28px] border border-[var(--color-border)] bg-white px-6 py-4 text-center shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 듣고 그대로 따라 말해보세요.</p>
                                </div>
                            </div>
                        </div>
                    </div>

                    <SpeechRecordingPanel
                        hasRecorded={hasRecorded}
                        isEvaluating={isEvaluating}
                        isShowingEvaluationComplete={isShowingEvaluationComplete}
                        recordingState={recordingState}
                        isDragApplied={false}
                        evaluationStatusText={evaluationStatusText}
                        evaluationError={evaluationError}
                        pronunciationResults={[]}
                        pronunciationDrills={[]}
                        recordedAudioUrl={recordedAudioUrl}
                        recordedDurationMs={recordedDurationMs}
                        recordedFileLabel={recordedFileLabel}
                        recordingElapsedMs={recordingElapsedMs}
                        recordingError={recordingError}
                        onRecord={handleRecord}
                        onConfirmRecording={() => void handleConfirmPracticeRecording()}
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
                {mode === "practice" && renderPractice()}
                {mode === "review" && renderReview()}
            </main>
        </div>
    );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { Header } from "@/components/shared/header";
import { Spinner } from "@/components/ui/spinner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { getPlacementStatus, submitPlacement } from "@/features/placement/api/placement-api";
import { PlacementIntro } from "@/features/placement/components/placement-intro";
import { PlacementStep } from "@/features/placement/components/placement-step";
import { PlacementResultPanel } from "@/features/placement/components/placement-result";
import { PLACEMENT_SENTENCES } from "@/features/placement/data/sentences";
import type { PlacementAttempt, PlacementResult } from "@/features/placement/types/placement";
import { toPlacementWordResults } from "@/features/placement/types/placement";
import { pollSpeechRecord, requestSpeechRecord } from "@/features/speech/api/search-api";
import { getAccessToken } from "@/lib/auth/token-store";
import { useTTS } from "@/lib/tts/provider";
import { reportError } from "@/lib/reporter";
import { showErrorToast } from "@/lib/toast";

type PageState = "loading" | "auth-required" | "intro" | "step" | "submitting" | "result";

/**
 * P3.15 — placement test 페이지의 메인 클라이언트 컴포넌트.
 *
 * 흐름:
 *   loading
 *     → (이미 완료) result 즉시 로드
 *     → (미완료)   intro
 *     → step (n번 반복)
 *     → submitting (BE 호출)
 *     → result
 *
 * 분석은 기존 발음 분석 파이프라인을 그대로 재사용한다(POST /speech/records → polling).
 * Placement 전용 분석 엔드포인트는 만들지 않음(작업 범위 가드).
 */
export default function PlacementPageClient() {
    const router = useRouter();
    const tts = useTTS();

    const [pageState, setPageState] = useState<PageState>("loading");
    const [stepIndex, setStepIndex] = useState(0);
    const [attempts, setAttempts] = useState<PlacementAttempt[]>([]);
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [result, setResult] = useState<PlacementResult | null>(null);
    const [loadError, setLoadError] = useState("");

    const totalSteps = PLACEMENT_SENTENCES.length;
    const currentSentence = PLACEMENT_SENTENCES[stepIndex];

    // 페이지 진입 시 placement 상태 확인 (이미 완료된 사용자는 결과 화면으로 점프)
    useEffect(() => {
        const token = typeof window === "undefined" ? null : getAccessToken();
        if (!token) {
            setPageState("auth-required");
            return;
        }

        let cancelled = false;
        (async () => {
            try {
                const status = await getPlacementStatus();
                if (cancelled) return;
                if (
                    status.placementCompleted &&
                    status.level &&
                    status.recommendedStartCategory
                ) {
                    setResult({
                        level: status.level,
                        weakSignatures: status.weakSignatures ?? [],
                        recommendedStartCategory: status.recommendedStartCategory,
                        completedAt: status.completedAt ?? "",
                    });
                    setPageState("result");
                } else {
                    setPageState("intro");
                }
            } catch (error) {
                if (cancelled) return;
                reportError(error, { context: "placement-page", operation: "load-status" });
                // 상태 조회 실패해도 진단 자체는 시작할 수 있게 한다.
                setLoadError("진단 상태를 불러오지 못했어요. 진단을 새로 시작할 수 있어요.");
                setPageState("intro");
            }
        })();

        return () => {
            cancelled = true;
        };
    }, []);

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "녹음 내용을 텍스트로 변환하고 있어요.";
        if (status === "EVALUATING") return "발음 결과를 분석하고 있어요.";
        return "발음 분석 결과를 불러오고 있어요.";
    };

    /**
     * 한 단계의 녹음 결과를 받아 분석 → attempts 누적 → 다음 단계 진행.
     * 마지막 단계면 BE submit 까지 진행한다.
     */
    const handleStepSubmit = useCallback(
        async (audioBlob: Blob, fileName: string) => {
            if (!currentSentence) return;
            setIsEvaluating(true);
            setEvaluationError("");
            setEvaluationStatusText("발음 분석을 요청하고 있어요.");

            try {
                const requestResponse = await requestSpeechRecord(
                    currentSentence.text,
                    audioBlob,
                    fileName,
                );
                setEvaluationStatusText("발음 분석 결과를 불러오고 있어요.");

                const finalResult = await pollSpeechRecord(requestResponse.result.jobId, {
                    onProgress: (status: string) => {
                        setEvaluationStatusText(getEvaluationStatusText(status));
                    },
                });

                const nextAttempt: PlacementAttempt = {
                    sentenceId: currentSentence.id,
                    sentenceText: currentSentence.text,
                    wordResults: toPlacementWordResults(finalResult.wordResults),
                };
                const allAttempts = [...attempts, nextAttempt];
                setAttempts(allAttempts);

                if (stepIndex + 1 >= totalSteps) {
                    // 마지막 단계 — BE 제출
                    setPageState("submitting");
                    try {
                        const placementResult = await submitPlacement({ attempts: allAttempts });
                        setResult(placementResult);
                        setPageState("result");
                    } catch (submitError) {
                        reportError(submitError, {
                            context: "placement-page",
                            operation: "submit",
                        });
                        showErrorToast("진단 결과 제출 중 오류가 발생했어요. 다시 시도해 주세요.");
                        setPageState("step");
                    }
                } else {
                    setStepIndex((prev) => prev + 1);
                }
            } catch (error) {
                reportError(error, { context: "placement-page", operation: "analyze" });
                const normalizedError = error as { message?: string };
                setEvaluationError(
                    normalizedError.message ?? "발음 분석 중 오류가 발생했어요. 다시 시도해 주세요.",
                );
            } finally {
                setIsEvaluating(false);
                setEvaluationStatusText("");
            }
        },
        [attempts, currentSentence, stepIndex, totalSteps],
    );

    const handleListen = useCallback(() => {
        if (!currentSentence) return;
        void tts.speak(currentSentence.text);
    }, [currentSentence, tts]);

    const handleStart = () => {
        setAttempts([]);
        setStepIndex(0);
        setPageState("step");
    };

    const handleSkip = () => {
        router.push("/speech");
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
                {pageState === "loading" && (
                    <div className="flex min-h-[40vh] flex-col items-center justify-center gap-4 text-[var(--color-text-secondary)]">
                        <Spinner className="h-8 w-8" />
                        <p>진단 정보를 불러오는 중이에요.</p>
                    </div>
                )}

                {pageState === "auth-required" && (
                    <Card className="mx-auto max-w-md">
                        <CardHeader>
                            <CardTitle>로그인이 필요해요</CardTitle>
                            <CardDescription>맞춤 진단 결과를 저장하려면 로그인이 필요합니다.</CardDescription>
                        </CardHeader>
                        <CardContent>
                            <Button onClick={() => router.push("/?login=1")} className="w-full">
                                로그인하러 가기
                            </Button>
                        </CardContent>
                    </Card>
                )}

                {pageState === "intro" && (
                    <div className="space-y-4">
                        {loadError && (
                            <p className="mx-auto max-w-2xl rounded-2xl bg-[rgba(220,80,40,0.08)] px-4 py-3 text-sm text-[var(--color-text-secondary)]">
                                {loadError}
                            </p>
                        )}
                        <PlacementIntro
                            totalSteps={totalSteps}
                            onStart={handleStart}
                            onSkip={handleSkip}
                        />
                    </div>
                )}

                {pageState === "step" && currentSentence && (
                    <PlacementStep
                        key={currentSentence.id}
                        sentence={currentSentence}
                        stepIndex={stepIndex}
                        totalSteps={totalSteps}
                        isEvaluating={isEvaluating}
                        evaluationStatusText={evaluationStatusText}
                        evaluationError={evaluationError}
                        onListen={handleListen}
                        onSubmit={handleStepSubmit}
                    />
                )}

                {pageState === "submitting" && (
                    <div className="flex min-h-[40vh] flex-col items-center justify-center gap-4 text-[var(--color-text-secondary)]">
                        <Spinner className="h-8 w-8" />
                        <p>결과를 정리하는 중이에요.</p>
                    </div>
                )}

                {pageState === "result" && result && <PlacementResultPanel result={result} />}
            </main>
        </div>
    );
}

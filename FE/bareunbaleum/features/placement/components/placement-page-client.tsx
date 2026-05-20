"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { ArrowLeft } from "lucide-react";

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
import { isAuthRequiredError } from "@/lib/api/client";
import { getAccessToken } from "@/lib/auth/token-store";
import { useTTS } from "@/lib/tts/provider";
import { reportError } from "@/lib/reporter";
import { showErrorToast } from "@/lib/toast";

type PageState = "loading" | "auth-required" | "intro" | "step" | "submitting" | "result";

const PERSIST_KEY = "placement_progress";
const PERSIST_TTL_MS = 60 * 60 * 1000; // 1시간

interface PlacementProgress {
    stepIndex: number;
    attempts: PlacementAttempt[];
    savedAt: number;
}

function loadProgress(): PlacementProgress | null {
    if (typeof window === "undefined") return null;
    try {
        const raw = localStorage.getItem(PERSIST_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw) as PlacementProgress;
        if (Date.now() - parsed.savedAt > PERSIST_TTL_MS) {
            localStorage.removeItem(PERSIST_KEY);
            return null;
        }
        return parsed;
    } catch {
        return null;
    }
}

function saveProgress(stepIndex: number, attempts: PlacementAttempt[]) {
    if (typeof window === "undefined") return;
    try {
        const data: PlacementProgress = { stepIndex, attempts, savedAt: Date.now() };
        localStorage.setItem(PERSIST_KEY, JSON.stringify(data));
    } catch {
        // 쓰기 실패 시 조용히 무시
    }
}

function clearProgress() {
    if (typeof window === "undefined") return;
    localStorage.removeItem(PERSIST_KEY);
}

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
 *
 * G-Fix: stepIndex, attempts를 localStorage에 저장해 새로고침 시 진행 상태 복구.
 *        pageState=step 일 때 URL 파라미터 ?step=<n>으로도 인코딩해 직접 접근 지원.
 * F-Fix: 분석 에러 발생 시 error 상태를 유지하며 retry/skip 버튼을 명시적으로 제공.
 *        에러 후 idle로 자동 복귀하지 않음.
 */
export default function PlacementPageClient() {
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    const tts = useTTS();

    const [pageState, setPageState] = useState<PageState>("loading");
    const [stepIndex, setStepIndex] = useState(0);
    const [attempts, setAttempts] = useState<PlacementAttempt[]>([]);
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    // F-Fix: 에러 상태 — 한번 세팅되면 사용자가 명시적으로 retry/skip 하기 전까지 유지
    const [evaluationError, setEvaluationError] = useState("");
    const [hasEvaluationError, setHasEvaluationError] = useState(false);
    const [result, setResult] = useState<PlacementResult | null>(null);
    const [loadError, setLoadError] = useState("");
    // 제출 에러 — 마지막 단계 BE submit 실패 시 retry/skip 제공
    const [submitError, setSubmitError] = useState("");

    // G-Fix: URL params 읽기 — 새로고침 시 step 복구
    const urlStepParam = searchParams.get("step");
    // 재진단 트리거: ?retake=1 이면 placementCompleted=true 여도 result 점프 스킵 → intro
    const urlRetakeParam = searchParams.get("retake");

    const totalSteps = PLACEMENT_SENTENCES.length;
    const currentSentence = PLACEMENT_SENTENCES[stepIndex];

    // 페이지 진입 시 placement 상태 확인 (이미 완료된 사용자는 결과 화면으로 점프)
    // G-Fix: localStorage에서 진행 상태를 먼저 체크해 중간 복구 여부 판단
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
                    status.recommendedStartCategory &&
                    urlRetakeParam !== "1"
                ) {
                    // 이미 완료 — 결과 즉시 표시, localStorage 잔여 상태 제거
                    clearProgress();
                    setResult({
                        level: status.level,
                        weakSignatures: status.weakSignatures ?? [],
                        recommendedStartCategory: status.recommendedStartCategory,
                        completedAt: status.completedAt ?? "",
                    });
                    setPageState("result");
                } else {
                    // 재진단: 이전 결과 / step 잔여 모두 초기화하고 intro 부터 시작
                    if (urlRetakeParam === "1") {
                        clearProgress();
                        setAttempts([]);
                        setStepIndex(0);
                        setResult(null);
                        // URL 에서 retake / step 파라미터 정리
                        const params = new URLSearchParams(searchParams.toString());
                        params.delete("retake");
                        params.delete("step");
                        router.replace(
                            `${pathname}${params.toString() ? `?${params.toString()}` : ""}`,
                            { scroll: false },
                        );
                        setPageState("intro");
                        return;
                    }
                    // G-Fix: localStorage에 저장된 진행 상태가 있으면 복구
                    const saved = loadProgress();
                    if (saved && saved.stepIndex < PLACEMENT_SENTENCES.length) {
                        setStepIndex(saved.stepIndex);
                        setAttempts(saved.attempts);
                        setPageState("step");
                        // URL도 동기화
                        const params = new URLSearchParams(searchParams.toString());
                        params.set("step", String(saved.stepIndex));
                        router.replace(`${pathname}?${params.toString()}`, { scroll: false });
                    } else if (urlStepParam !== null) {
                        // URL에 step이 있지만 localStorage가 없는 경우 — intro로 리셋
                        const params = new URLSearchParams(searchParams.toString());
                        params.delete("step");
                        router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
                        setPageState("intro");
                    } else {
                        setPageState("intro");
                    }
                }
            } catch (error) {
                if (cancelled) return;
                reportError(error, { context: "placement-page", operation: "load-status" });
                // 상태 조회 실패해도 진단 자체는 시작할 수 있게 한다.
                setLoadError("진단 상태를 불러오지 못했어요. 진단을 새로 시작할 수 있어요.");

                // G-Fix: 에러 시에도 localStorage 복구 시도
                const saved = loadProgress();
                if (saved && saved.stepIndex < PLACEMENT_SENTENCES.length) {
                    setStepIndex(saved.stepIndex);
                    setAttempts(saved.attempts);
                    setPageState("step");
                } else {
                    setPageState("intro");
                }
            }
        })();

        return () => {
            cancelled = true;
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "녹음 내용을 텍스트로 변환하고 있어요.";
        if (status === "EVALUATING") return "발음 결과를 분석하고 있어요.";
        return "발음 분석 결과를 불러오고 있어요.";
    };

    // G-Fix: stepIndex/attempts 변경 시 localStorage에 저장
    useEffect(() => {
        if (pageState === "step") {
            saveProgress(stepIndex, attempts);
            // URL도 동기화
            const params = new URLSearchParams(searchParams.toString());
            params.set("step", String(stepIndex));
            router.replace(`${pathname}?${params.toString()}`, { scroll: false });
        }
    // searchParams를 deps에 넣으면 무한 루프가 되므로 intentionally omit
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [stepIndex, pageState]);

    /**
     * 한 단계의 녹음 결과를 받아 분석 → attempts 누적 → 다음 단계 진행.
     * 마지막 단계면 BE submit 까지 진행한다.
     *
     * F-Fix: 에러 발생 시 hasEvaluationError=true로 상태 유지, idle로 자동 복귀 X.
     *        사용자는 "다시 시도" 또는 "이 문장 건너뛰기" 중 하나를 선택해야 한다.
     */
    const handleStepSubmit = useCallback(
        async (audioBlob: Blob, fileName: string) => {
            if (!currentSentence) return;
            // F-Fix: 이전 에러 상태 클리어
            setHasEvaluationError(false);
            setEvaluationError("");
            setIsEvaluating(true);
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
                        clearProgress();
                        setResult(placementResult);
                        setPageState("result");
                        // URL에서 step 파라미터 제거
                        const params = new URLSearchParams(searchParams.toString());
                        params.delete("step");
                        router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
                    } catch (submitErr) {
                        reportError(submitErr, {
                            context: "placement-page",
                            operation: "submit",
                        });
                        // F-Fix: submit 실패 시 에러 상태 보존, step 화면으로 복귀
                        setSubmitError("진단 결과 제출 중 오류가 발생했어요.");
                        setPageState("step");
                    }
                } else {
                    const nextStep = stepIndex + 1;
                    setStepIndex(nextStep);
                    // G-Fix: 다음 단계로 넘어갈 때 localStorage 업데이트
                    saveProgress(nextStep, allAttempts);
                }
            } catch (error) {
                reportError(error, { context: "placement-page", operation: "analyze" });
                // Track-P — auth-required 는 글로벌 listener 가 dialog + toast 처리.
                // 토큰이 만료된 케이스에 inline error 까지 띄우면 dialog 와 중복.
                if (isAuthRequiredError(error)) {
                    setHasEvaluationError(false);
                    setEvaluationError("");
                    return;
                }
                const normalizedError = error as { message?: string };
                const errorMsg = normalizedError.message ?? "발음 분석 중 오류가 발생했어요. 다시 시도해 주세요.";
                setEvaluationError(errorMsg);
                // F-Fix: 에러 상태 표시 플래그 — idle로 자동 복귀하지 않음
                setHasEvaluationError(true);
            } finally {
                setIsEvaluating(false);
                setEvaluationStatusText("");
            }
        },
        [attempts, currentSentence, pathname, router, searchParams, stepIndex, totalSteps],
    );

    // F-Fix: 에러 후 다시 시도 — evaluationError 상태를 초기화하고 같은 단계 유지
    const handleRetryAfterError = useCallback(() => {
        setHasEvaluationError(false);
        setEvaluationError("");
        setSubmitError("");
    }, []);

    // F-Fix: 이 문장 건너뛰기 — 현재 단계를 attempts에 빈 결과로 추가하고 다음으로 진행
    const handleSkipStep = useCallback(async () => {
        if (!currentSentence) return;
        setHasEvaluationError(false);
        setEvaluationError("");
        setSubmitError("");

        // 빈 결과로 attempt 기록
        const skipAttempt: PlacementAttempt = {
            sentenceId: currentSentence.id,
            sentenceText: currentSentence.text,
            wordResults: [],
        };
        const allAttempts = [...attempts, skipAttempt];
        setAttempts(allAttempts);

        if (stepIndex + 1 >= totalSteps) {
            // 마지막 단계였으면 제출 시도
            setPageState("submitting");
            try {
                const placementResult = await submitPlacement({ attempts: allAttempts });
                clearProgress();
                setResult(placementResult);
                setPageState("result");
                const params = new URLSearchParams(searchParams.toString());
                params.delete("step");
                router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
            } catch (submitErr) {
                reportError(submitErr, { context: "placement-page", operation: "submit-after-skip" });
                showErrorToast("진단 결과 제출 중 오류가 발생했어요. 다시 시도해 주세요.");
                setPageState("step");
            }
        } else {
            const nextStep = stepIndex + 1;
            setStepIndex(nextStep);
            saveProgress(nextStep, allAttempts);
        }
    }, [attempts, currentSentence, pathname, router, searchParams, stepIndex, totalSteps]);

    // F-Fix: submit 에러 후 재시도 — 마지막 단계에서 BE 제출만 다시 시도
    const handleRetrySubmit = useCallback(async () => {
        setSubmitError("");
        setPageState("submitting");
        try {
            const placementResult = await submitPlacement({ attempts });
            clearProgress();
            setResult(placementResult);
            setPageState("result");
            const params = new URLSearchParams(searchParams.toString());
            params.delete("step");
            router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
        } catch (submitErr) {
            reportError(submitErr, { context: "placement-page", operation: "submit-retry" });
            setSubmitError("진단 결과 제출 중 오류가 발생했어요.");
            setPageState("step");
        }
    }, [attempts, pathname, router, searchParams]);

    const handleListen = useCallback(() => {
        if (!currentSentence) return;
        void tts.speak(currentSentence.text);
    }, [currentSentence, tts]);

    const handleStart = () => {
        clearProgress();
        setAttempts([]);
        setStepIndex(0);
        setHasEvaluationError(false);
        setEvaluationError("");
        setSubmitError("");
        setPageState("step");
    };

    // 재진단: 결과 화면에서 다시 진단 시작 — handleStart 와 동일하지만 result 상태도 초기화
    const handleRetake = () => {
        clearProgress();
        setAttempts([]);
        setStepIndex(0);
        setHasEvaluationError(false);
        setEvaluationError("");
        setSubmitError("");
        setResult(null);
        setPageState("intro");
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
                    <div className="space-y-4">
                        <div className="flex">
                            <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                onClick={handleSkip}
                                className="-ml-2 h-9 rounded-2xl px-2 text-[var(--color-text-secondary)] hover:bg-[var(--color-primary-100)] hover:text-[var(--color-text-primary)]"
                            >
                                <ArrowLeft className="h-4 w-4" />
                                나중에 하기
                            </Button>
                        </div>
                        {/* F-Fix: submit 에러 배너 — 마지막 단계 BE 제출 실패 시 */}
                        {submitError && (
                            <div className="mx-auto max-w-2xl rounded-2xl border border-[var(--color-error)]/30 bg-[rgba(220,80,40,0.06)] px-4 py-4">
                                <p className="mb-3 text-sm font-semibold text-[var(--color-error)]">
                                    {submitError}
                                </p>
                                <div className="flex gap-3">
                                    <Button
                                        size="sm"
                                        onClick={() => void handleRetrySubmit()}
                                        className="bg-[var(--color-error)] text-white hover:bg-[color-mix(in_srgb,var(--color-error)_90%,black)]"
                                    >
                                        다시 제출하기
                                    </Button>
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => router.push("/speech")}
                                        className="border-[var(--color-border)]"
                                    >
                                        나중에 하기
                                    </Button>
                                </div>
                            </div>
                        )}
                        <PlacementStep
                            key={currentSentence.id}
                            sentence={currentSentence}
                            stepIndex={stepIndex}
                            totalSteps={totalSteps}
                            isEvaluating={isEvaluating}
                            evaluationStatusText={evaluationStatusText}
                            evaluationError={evaluationError}
                            hasEvaluationError={hasEvaluationError}
                            onListen={handleListen}
                            onSubmit={handleStepSubmit}
                            onRetryAfterError={handleRetryAfterError}
                            onSkipStep={() => void handleSkipStep()}
                        />
                    </div>
                )}

                {pageState === "submitting" && (
                    <div className="flex min-h-[40vh] flex-col items-center justify-center gap-4 text-[var(--color-text-secondary)]">
                        <Spinner className="h-8 w-8" />
                        <p>결과를 정리하는 중이에요.</p>
                    </div>
                )}

                {pageState === "result" && result && (
                    <PlacementResultPanel result={result} onRetake={handleRetake} />
                )}
            </main>
        </div>
    );
}

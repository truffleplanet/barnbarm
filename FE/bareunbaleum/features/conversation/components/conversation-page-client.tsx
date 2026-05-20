"use client";

import { useMemo, useEffect, useRef, useState } from "react";
import { ArrowLeft, RotateCw } from "lucide-react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";
import {
    type ConversationAnalysisCompletedResult,
    pollConversationAnalysis,
    requestConversationAnalysis,
} from "@/features/conversation/api/conversation-analysis-api";
import { createNextConversation } from "@/features/conversation/api/create-next-conversation-api";
import { createConversationSession } from "@/features/conversation/api/create-conversation-api";
import { NextQuestionPanel } from "@/features/conversation/components/next-question-panel";
import { PronunciationResultList } from "@/features/speech/components/speech-pronunciation-result-list";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { isAuthRequiredError } from "@/lib/api/client";
import { showErrorToast } from "@/lib/toast";
import { useConversationCategoryLabel } from "@/lib/i18n/use-translation";

type FeedbackLevel = "우수" | "좋음" | "중간" | "보완 필요" | "나쁨";
type ViewState = "group" | "practice" | "result";
type ConversationCategory = "SHOPPING" | "EMERGENCY" | "DIRECTIONS" | "TRANSPORTATION" | "MEDICAL" | "ACCOMMODATION" | "BANKING" | "WORK_AND_SCHOOL" | "LEISURE";
type GroupId = "shopping" | "emergency" | "directions" | "transportation" | "medical" | "accommodation" | "banking" | "work_and_school" | "leisure";

/** 한 turn 의 대화 이력 항목 */
interface ConversationTurnRecord {
    turnIndex: number;
    prompt: string;
    userAnswer: string;
    contextScore: number;
    contextGrade: string;
}

type ScenarioTemplate = {
    groupId: GroupId;
    groupLabel: ConversationCategory;
    title: string;
    description: string;
};

type ScenarioItem = ScenarioTemplate & {
    id: string;
    prompt: string;
    sessionId: number;
};

/**
 * G-Fix: 회화 세션 상태를 localStorage에 저장해 새로고침 시 복구.
 * sessionId + prompt를 저장해 새로고침 후 practice 뷰로 복구한다.
 * 단, 녹음/분석 결과는 저장하지 않음 — 새로고침 후에는 다시 녹음이 필요하다.
 */
const CONVERSATION_SESSION_KEY = "conversation_session";
const CONVERSATION_SESSION_TTL_MS = 30 * 60 * 1000; // 30분

interface PersistedConversationSession {
    groupId: GroupId;
    sessionId: number;
    prompt: string;
    savedAt: number;
}

function saveConversationSession(groupId: GroupId, sessionId: number, prompt: string) {
    if (typeof window === "undefined") return;
    try {
        const data: PersistedConversationSession = { groupId, sessionId, prompt, savedAt: Date.now() };
        localStorage.setItem(CONVERSATION_SESSION_KEY, JSON.stringify(data));
    } catch { /* ignore */ }
}

function loadConversationSession(): PersistedConversationSession | null {
    if (typeof window === "undefined") return null;
    try {
        const raw = localStorage.getItem(CONVERSATION_SESSION_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw) as PersistedConversationSession;
        if (Date.now() - parsed.savedAt > CONVERSATION_SESSION_TTL_MS) {
            localStorage.removeItem(CONVERSATION_SESSION_KEY);
            return null;
        }
        return parsed;
    } catch {
        return null;
    }
}

function clearConversationSession() {
    if (typeof window === "undefined") return;
    localStorage.removeItem(CONVERSATION_SESSION_KEY);
}

const FEEDBACK_TRANSITION_DELAY_MS = 2200;
const AUTO_ADVANCE_PREF_KEY = "conversation_auto_advance";

const groups: ScenarioTemplate[] = [
    { groupId: "shopping", groupLabel: "SHOPPING", title: "쇼핑/구매", description: "음식 주문, 물건 구매, 환불, 가격 문의, 흥정 등 소비 활동과 관련된 상황을 연습합니다." },
    { groupId: "emergency", groupLabel: "EMERGENCY", title: "응급/긴급상황", description: "화재 신고, 응급실 방문, CPR 요청, 사고 신고 등 위험하거나 긴급한 상황을 다룹니다." },
    { groupId: "directions", groupLabel: "DIRECTIONS", title: "길 묻기/위치 안내", description: "길 찾기, 위치 확인, 교통수단 경로 문의 등 장소와 이동 경로를 묻는 상황 중심입니다." },
    { groupId: "transportation", groupLabel: "TRANSPORTATION", title: "교통/이동수단", description: "버스, 지하철, 택시, 기차, 비행기 등 다양한 교통수단 이용 중 대화를 연습합니다." },
    { groupId: "medical", groupLabel: "MEDICAL", title: "의료/병원", description: "병원 접수, 증상 설명, 약 문의, 예약 변경 등 의료 서비스 이용 상황을 다룹니다." },
    { groupId: "accommodation", groupLabel: "ACCOMMODATION", title: "숙박", description: "호텔 체크인, 객실 문제, 와이파이 문의, 체크아웃 등 숙박 관련 상황을 포함합니다." },
    { groupId: "banking", groupLabel: "BANKING", title: "은행/금융", description: "계좌 개설, 카드 분실, 송금, 환전, 대출 상담 등 금융 서비스 이용 상황을 다룹니다." },
    { groupId: "work_and_school", groupLabel: "WORK_AND_SCHOOL", title: "직장/학교", description: "회사 업무, 회의, 면접, 교수 및 동료와의 소통 등 직장과 학교 생활을 연습합니다." },
    { groupId: "leisure", groupLabel: "LEISURE", title: "여가/취미", description: "영화, 운동, 캠핑, 독서 모임, 취미 활동 등 여가 생활과 관련된 대화를 다룹니다." },
];

const groupById: Record<GroupId, ScenarioTemplate> = groups.reduce(
    (acc, group) => {
        acc[group.groupId] = group;
        return acc;
    },
    {} as Record<GroupId, ScenarioTemplate>,
);

const levelTone: Record<FeedbackLevel, string> = {
    우수: "bg-[#d4ecd9] text-[#1a6b35]",
    좋음: "bg-[#e8f6ec] text-[#2f8f4e]",
    중간: "bg-[#fff3df] text-[#c07b1f]",
    "보완 필요": "bg-[#fdeaea] text-[#d45c5c]",
    나쁨: "bg-[#fdeaea] text-[#d45c5c]",
};

function createScenarioFromApi(groupId: GroupId, sessionId: number, question: string): ScenarioItem {
    const template = groupById[groupId];
    return { ...template, id: `${groupId}-${sessionId}`, prompt: question, sessionId };
}

function getPronunciationGrade(wordResults: PronunciationResultItem[]): FeedbackLevel | null {
    if (wordResults.length === 0) return null;
    const correctRate = wordResults.filter((item) => item.isCorrect).length / wordResults.length;
    if (correctRate >= 0.9) return "좋음";
    if (correctRate >= 0.7) return "중간";
    if (correctRate >= 0.4) return "보완 필요";
    return "나쁨";
}

export default function ConversationPageClient() {
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    const categoryLabel = useConversationCategoryLabel();

    const [view, setView] = useState<ViewState>("group");
    const [selectedGroup, setSelectedGroup] = useState<GroupId | null>(null);
    const [selectedScenario, setSelectedScenario] = useState<ScenarioItem | null>(null);
    const [isFetchingScenario, setIsFetchingScenario] = useState(false);
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [isShowingEvaluationComplete, setIsShowingEvaluationComplete] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [analysisResult, setAnalysisResult] = useState<ConversationAnalysisCompletedResult | null>(null);
    const [nextQuestionForRequest, setNextQuestionForRequest] = useState<string | null>(null);
    /** 자동 진행 토글 — localStorage 에 저장해 세션 간 유지 */
    const [autoAdvance, setAutoAdvance] = useState(false);
    /** 현재 세션의 turn 이력 */
    const [turnHistory, setTurnHistory] = useState<ConversationTurnRecord[]>([]);
    const [turnIndex, setTurnIndex] = useState(0);

    const hydrationDoneRef = useRef(false);
    const cancelledRef = useRef(false);

    useEffect(() => {
        return () => {
            cancelledRef.current = true;
            // 다른 화면으로 이동(unmount)하면 저장 세션 정리 — 떠난 뒤 재진입 시 옛 세션이 복구되지 않도록.
            // (speech-page-client 의 clearSpeechText 와 동일 패턴; 새로고침엔 cleanup 이 안 돌아 복구는 유지)
            clearConversationSession();
        };
    }, []);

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

    const pronunciationResults = analysisResult?.pronunciationEvaluation.wordResults ?? [];
    const pronunciationDrills = analysisResult?.pronunciationEvaluation.drills ?? [];
    const contextGrade = analysisResult?.contextEvaluation.grade ?? "중간";
    const pronunciationGrade = useMemo(() => getPronunciationGrade(pronunciationResults), [pronunciationResults]);

    // G-Fix: 새로고침 시 localStorage에서 세션 복구 + autoAdvance 환경설정 로드
    useEffect(() => {
        if (hydrationDoneRef.current) return;
        hydrationDoneRef.current = true;

        // autoAdvance 선호 복구
        try {
            const pref = localStorage.getItem(AUTO_ADVANCE_PREF_KEY);
            if (pref === "true") setAutoAdvance(true);
        } catch { /* ignore */ }

        // 세션 복구는 새로고침(reload) 진입에서만 — 상단 nav 등 일반 내비게이션은 그룹 선택 화면부터 시작.
        const navEntries = typeof performance !== "undefined" ? performance.getEntriesByType("navigation") : [];
        const isReload = navEntries.length > 0 && (navEntries[0] as PerformanceNavigationTiming).type === "reload";
        if (!isReload) return;

        const saved = loadConversationSession();
        if (!saved) return;

        // 저장된 세션이 있으면 practice 뷰로 복구
        const scenario = createScenarioFromApi(saved.groupId, saved.sessionId, saved.prompt);
        setSelectedGroup(saved.groupId);
        setSelectedScenario(scenario);
        setView("practice");

        // URL에 group 파라미터 반영
        const params = new URLSearchParams(searchParams.toString());
        params.set("group", saved.groupId);
        router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const resetEvaluationState = () => {
        setEvaluationError("");
        setEvaluationStatusText("");
        setIsEvaluating(false);
        setIsShowingEvaluationComplete(false);
        setAnalysisResult(null);
    };

    const resetPracticeUi = () => {
        resetRecorder();
        resetEvaluationState();
    };

    const handleAutoAdvanceToggle = (enabled: boolean) => {
        setAutoAdvance(enabled);
        try {
            localStorage.setItem(AUTO_ADVANCE_PREF_KEY, String(enabled));
        } catch { /* ignore */ }
    };

    const applyAnalysisResult = async (result: ConversationAnalysisCompletedResult, currentPrompt: string) => {
        setEvaluationStatusText("회화 분석이 완료됐어요.");
        setIsShowingEvaluationComplete(true);
        await new Promise((resolve) => window.setTimeout(resolve, FEEDBACK_TRANSITION_DELAY_MS));
        if (cancelledRef.current) return;

        handleConfirmRecording();
        setAnalysisResult(result);
        setNextQuestionForRequest(result.nextQuestion);
        setIsShowingEvaluationComplete(false);

        // turn 이력 쌓기
        setTurnHistory((prev) => [
            ...prev,
            {
                turnIndex: turnIndex,
                prompt: currentPrompt,
                userAnswer: result.userAnswer,
                contextScore: result.contextEvaluation.score,
                contextGrade: result.contextEvaluation.grade,
            },
        ]);
        setTurnIndex((prev) => prev + 1);
        setView("result");
    };

    const getEvaluationStatusText = (status: string) => {
        if (status === "PENDING") return "회화 분석을 진행하고 있어요.";
        return "회화 분석 결과를 불러오고 있어요.";
    };

    const loadScenario = async (groupId: GroupId) => {
        setIsFetchingScenario(true);
        try {
            const response = await createConversationSession(groupById[groupId].groupLabel);
            setSelectedGroup(groupId);
            const scenario = createScenarioFromApi(groupId, response.sessionId, response.question);
            setSelectedScenario(scenario);
            setNextQuestionForRequest(null);
            setTurnHistory([]);
            setTurnIndex(0);
            resetPracticeUi();
            setView("practice");
            // G-Fix: 세션 저장
            saveConversationSession(groupId, response.sessionId, response.question);
            // URL 업데이트
            const params = new URLSearchParams(searchParams.toString());
            params.set("group", groupId);
            router.replace(`${pathname}?${params.toString()}`, { scroll: false });
        } catch (error) {
            // Track-P — auth-required 는 글로벌 listener 가 dialog + toast 처리.
            if (isAuthRequiredError(error)) {
                return;
            }
            const message = error instanceof Error ? error.message : "회화 질문을 불러오지 못했습니다.";
            showErrorToast("회화 질문을 불러오지 못했습니다.", message);
        } finally {
            setIsFetchingScenario(false);
        }
    };

    const handleSelectGroup = async (groupId: GroupId) => {
        await loadScenario(groupId);
    };

    const handleAnotherScenario = async () => {
        if (!selectedGroup) {
            setView("group");
            return;
        }
        await loadScenario(selectedGroup);
    };

    const handleRetry = () => {
        handleRetryRecording();
        resetEvaluationState();
        setView("practice");
    };

    const handleBackToGroup = () => {
        resetPracticeUi();
        setSelectedScenario(null);
        setNextQuestionForRequest(null);
        setTurnHistory([]);
        setTurnIndex(0);
        setView("group");
        // G-Fix: 그룹 선택 화면으로 돌아갈 때 저장 세션 제거
        clearConversationSession();
        const params = new URLSearchParams(searchParams.toString());
        params.delete("group");
        router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
    };

    // 상단 nav '실전 회화' 재클릭 등으로 group 파라미터가 사라지면(이전엔 있었음) 그룹 선택 화면으로 초기화.
    const prevGroupParamRef = useRef<string | null>(null);
    useEffect(() => {
        const groupParam = searchParams.get("group");
        if (prevGroupParamRef.current && !groupParam && view !== "group") {
            handleBackToGroup();
        }
        prevGroupParamRef.current = groupParam;
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [searchParams, view]);

    const handleMoveToNextQuestion = async () => {
        if (!selectedScenario || !analysisResult?.nextQuestion) return;
        // 자동 진행 타이머와 수동 '다음 질문' 버튼이 거의 동시에 호출해도
        // createNextConversation 이 중복 발사되지 않도록 in-flight 가드.
        if (isFetchingScenario) return;

        setIsFetchingScenario(true);
        try {
            const response = await createNextConversation({
                sessionId: selectedScenario.sessionId,
                nextQuestion: analysisResult.nextQuestion,
            });

            const updatedScenario = {
                ...selectedScenario,
                sessionId: response.sessionId,
                prompt: response.question,
            };
            setSelectedScenario(updatedScenario);
            handleRetryRecording();
            resetEvaluationState();
            setView("practice");
            // G-Fix: 다음 질문으로 넘어갈 때도 세션 업데이트
            if (selectedGroup) {
                saveConversationSession(selectedGroup, response.sessionId, response.question);
            }
        } catch (error) {
            if (isAuthRequiredError(error)) {
                return;
            }
            const message = error instanceof Error ? error.message : "다음 질문을 불러오지 못했습니다.";
            showErrorToast("다음 질문을 불러오지 못했습니다.", message);
        } finally {
            setIsFetchingScenario(false);
        }
    };

    const handleConfirmAndAnalyzeRecording = async () => {
        if (!selectedScenario) return;
        if (!recordedAudioBlob) {
            setEvaluationError("녹음 파일을 찾을 수 없어요. 다시 녹음해 주세요.");
            return;
        }

        setIsEvaluating(true);
        setIsShowingEvaluationComplete(false);
        setEvaluationError("");
        setEvaluationStatusText("회화 분석을 요청하고 있어요.");

        const currentPrompt = selectedScenario.prompt;

        try {
            const requestResponse = await requestConversationAnalysis(
                selectedScenario.sessionId,
                recordedAudioBlob,
                recordedFileLabel,
                nextQuestionForRequest ?? undefined,
            );
            if (cancelledRef.current) return;
            setEvaluationStatusText("회화 분석 결과를 불러오고 있어요.");

            const finalResult = await pollConversationAnalysis(requestResponse.jobId, {
                onProgress: (status) => {
                    if (!cancelledRef.current) setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });
            if (cancelledRef.current) return;

            await applyAnalysisResult(finalResult, currentPrompt);
        } catch (error) {
            if (cancelledRef.current) return;
            if (isAuthRequiredError(error)) {
                setEvaluationError("");
                setIsShowingEvaluationComplete(false);
                return;
            }
            const message = error instanceof Error ? error.message : "회화 분석 중 오류가 발생했어요.";
            setEvaluationError(message);
            setIsShowingEvaluationComplete(false);
        } finally {
            if (!cancelledRef.current) setIsEvaluating(false);
        }
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-6xl px-4 py-8">
                {view === "group" && (
                    <section className="space-y-8 py-8">
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">실전 회화</p>
                            <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">상황별 회화를 선택해 보세요</h1>
                            <p className="mx-auto max-w-3xl text-sm leading-7 text-[var(--color-text-secondary)]">
                                카테고리를 선택하면 해당 회화 질문을 서버에서 바로 받아와 연습할 수 있습니다.
                            </p>
                        </div>

                        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                            {groups.map((group) => (
                                <button
                                    key={group.groupId}
                                    type="button"
                                    onClick={() => void handleSelectGroup(group.groupId)}
                                    disabled={isFetchingScenario}
                                    className="group rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-left shadow-[0_10px_24px_rgba(91,58,41,0.04)] transition-all hover:-translate-y-1 hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-100)] disabled:cursor-not-allowed disabled:opacity-60"
                                >
                                    <div className="mb-4 inline-flex rounded-full bg-[var(--color-brown-100)] px-3 py-1 text-sm font-bold text-[var(--color-brown-400)]">{categoryLabel(group.groupId)}</div>
                                    <p className="mb-3 text-lg font-bold text-[var(--color-text-primary)]">{group.title}</p>
                                    <p className="text-sm leading-7 text-[var(--color-text-secondary)]">{group.description}</p>
                                </button>
                            ))}
                        </div>
                    </section>
                )}

                {view === "practice" && selectedScenario && (
                    <section className="space-y-6 py-8">
                        <div className="flex">
                            <Button
                                variant="ghost"
                                size="sm"
                                onClick={handleBackToGroup}
                                disabled={isFetchingScenario || isEvaluating}
                                className="-ml-2 h-9 rounded-2xl px-2 text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                            >
                                <ArrowLeft className="h-4 w-4" />
                                처음으로
                            </Button>
                        </div>
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{categoryLabel(selectedScenario.groupId)}</p>
                            <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                        </div>

                        <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                            <div className="flex items-center justify-between gap-3">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
                                <Button
                                    variant="outline"
                                    size="icon"
                                    onClick={() => void handleAnotherScenario()}
                                    disabled={isFetchingScenario || isEvaluating}
                                    className="h-10 w-10 border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                                >
                                    <RotateCw className={`h-4 w-4 ${isFetchingScenario ? "animate-spin" : ""}`} />
                                </Button>
                            </div>
                            <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
                        </div>

                        <div className="min-h-[420px]">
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
                                onConfirmRecording={() => void handleConfirmAndAnalyzeRecording()}
                                onRetryRecording={handleRetryRecording}
                            />
                        </div>
                    </section>
                )}

                {view === "result" && selectedScenario && analysisResult && (
                    <section className="space-y-6 py-8">
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{categoryLabel(selectedScenario.groupId)}</p>
                            <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                            {turnHistory.length > 0 && (
                                <p className="text-xs text-[var(--color-text-secondary)]">
                                    {turnIndex}번째 답변 완료 · 누적 {turnHistory.length}턴
                                </p>
                            )}
                        </div>

                        <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                            <div className="flex items-center justify-between gap-3">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
                                <Button
                                    variant="outline"
                                    size="icon"
                                    onClick={() => void handleAnotherScenario()}
                                    disabled={isFetchingScenario}
                                    className="h-10 w-10 border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                                >
                                    <RotateCw className={`h-4 w-4 ${isFetchingScenario ? "animate-spin" : ""}`} />
                                </Button>
                            </div>
                            <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
                            {analysisResult.userAnswer && (
                                <div className="mt-3 rounded-[16px] bg-[var(--color-surface)] px-4 py-3">
                                    <p className="text-xs font-medium text-[var(--color-text-secondary)]">내 답변</p>
                                    <p className="mt-1 text-sm text-[var(--color-text-primary)]">{analysisResult.userAnswer}</p>
                                </div>
                            )}
                        </div>

                        <div className="grid gap-6 md:grid-cols-2">
                            <section className="space-y-5 rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)] md:p-8">
                                <div className="flex flex-wrap gap-3">
                                    <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[contextGrade]}`}>맥락 {contextGrade}</span>
                                </div>

                                {/*
                                  * LLM이 산출하는 raw score는 동일 입력에도 ±10~15 변동이 흔하다.
                                  * 학습자에게 큰 글씨로 점수를 노출하면 "어제 79 → 오늘 71" 같은
                                  * 표면 노이즈가 실력 후퇴처럼 보여 신뢰가 깎인다. BE 가 score 에서
                                  * deterministic 매핑한 ``contextGrade`` 를 1차 신호로, 점수는
                                  * 참고치로 작게 노출 (LLM/prompt 무수정 — UI 레벨 완화).
                                  */}
                                <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">맥락 평가</p>
                                    <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{contextGrade}</p>
                                    <p className="mt-1 text-xs text-[var(--color-text-secondary)]">참고 점수 {analysisResult.contextEvaluation.score}점</p>
                                </div>

                                <div className="rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">맥락 총평</p>
                                    <p className="mt-3 text-sm leading-7 text-[var(--color-text-primary)]">{analysisResult.contextEvaluation.feedback}</p>
                                </div>
                            </section>

                            <section className="space-y-5 rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)] md:p-8">
                                <div className="flex flex-wrap gap-3">
                                    {pronunciationGrade !== null ? (
                                        <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[pronunciationGrade]}`}>발음 {pronunciationGrade}</span>
                                    ) : (
                                        <span className="inline-flex rounded-full bg-[var(--color-surface)] px-3 py-1 text-sm font-bold text-[var(--color-text-secondary)]">발음 측정 불가</span>
                                    )}
                                </div>

                                <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 요약</p>
                                    <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{pronunciationGrade ?? "측정 불가"}</p>
                                </div>

                                {pronunciationResults.length > 0 ? (
                                    <div className="space-y-2">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">단어별 발음 결과</p>
                                        <PronunciationResultList
                                            results={pronunciationResults}
                                            drills={pronunciationDrills}
                                            recordedAudioUrl={recordedAudioUrl}
                                            onRetry={handleRetry}
                                        />
                                    </div>
                                ) : null}
                            </section>
                        </div>

                        {/* 다음 질문 패널 — nextQuestion 이 있을 때만 표시 */}
                        {analysisResult.nextQuestion && (
                            <NextQuestionPanel
                                nextQuestion={analysisResult.nextQuestion}
                                isLoading={isFetchingScenario}
                                onNext={() => void handleMoveToNextQuestion()}
                                autoAdvance={autoAdvance}
                                onAutoAdvanceToggle={handleAutoAdvanceToggle}
                            />
                        )}

                        {/* 이전 턴 이력 — 2턴 이상일 때 accordion 없이 간략히 표시 */}
                        {turnHistory.length > 1 && (
                            <div className="rounded-[24px] border border-[var(--color-border)] bg-white p-5 shadow-[0_4px_12px_rgba(91,58,41,0.04)]">
                                <p className="mb-3 text-sm font-semibold text-[var(--color-text-secondary)]">이전 턴 요약</p>
                                <ol className="space-y-2">
                                    {turnHistory.slice(0, -1).map((turn) => (
                                        <li
                                            key={turn.turnIndex}
                                            className="flex items-start gap-3 rounded-[14px] bg-[var(--color-surface)] px-4 py-3"
                                        >
                                            <span className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[var(--color-brown-100)] text-xs font-bold text-[var(--color-brown-400)]">
                                                {turn.turnIndex + 1}
                                            </span>
                                            <div className="min-w-0 flex-1">
                                                <p className="truncate text-xs font-medium text-[var(--color-text-secondary)]">{turn.prompt}</p>
                                                <p className="mt-0.5 truncate text-sm text-[var(--color-text-primary)]">{turn.userAnswer}</p>
                                            </div>
                                            <span className="shrink-0 text-xs font-semibold text-[var(--color-text-secondary)]">
                                                {turn.contextScore}점
                                            </span>
                                        </li>
                                    ))}
                                </ol>
                            </div>
                        )}

                        <div className="flex flex-wrap items-center justify-between gap-3">
                            <Button variant="outline" onClick={handleBackToGroup} disabled={isFetchingScenario} className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]">
                                처음으로
                            </Button>

                            <Button onClick={handleRetry} disabled={isFetchingScenario} className="bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                                다시 연습하기
                            </Button>
                        </div>
                    </section>
                )}
            </main>
        </div>
    );
}

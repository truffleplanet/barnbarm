"use client";

import { useMemo, useState } from "react";
import { Lightbulb } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";
import {
    type ConversationAnalysisCompletedResult,
    pollConversationAnalysis,
    requestConversationAnalysis,
} from "@/features/conversation/api/conversation-analysis-api";
import { createConversationSession } from "@/features/conversation/api/create-conversation-api";
import { PronunciationResultList } from "@/features/speech/components/speech-pronunciation-result-list";
import { SpeechRecordingPanel } from "@/features/speech/components/speech-recording-panel";
import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { showErrorToast } from "@/lib/toast";

type FeedbackLevel = "좋음" | "중간" | "보완 필요";
type ViewState = "group" | "practice" | "result";
type ConversationCategory = "SHOPPING" | "EMERGENCY" | "DIRECTIONS" | "TRANSPORTATION" | "MEDICAL" | "ACCOMMODATION" | "BANKING" | "WORK_AND_SCHOOL" | "LEISURE";
type GroupId = "shopping" | "emergency" | "directions" | "transportation" | "medical" | "accommodation" | "banking" | "work_and_school" | "leisure";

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

const FEEDBACK_TRANSITION_DELAY_MS = 2200;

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
    좋음: "bg-[#e8f6ec] text-[#2f8f4e]",
    중간: "bg-[#fff3df] text-[#c07b1f]",
    "보완 필요": "bg-[#fdeaea] text-[#d45c5c]",
};

function createScenarioFromApi(groupId: GroupId, sessionId: number, question: string): ScenarioItem {
    const template = groupById[groupId];
    return { ...template, id: `${groupId}-${sessionId}`, prompt: question, sessionId };
}

function getPronunciationGrade(wordResults: PronunciationResultItem[]): FeedbackLevel {
    if (wordResults.length === 0) return "중간";
    const correctCount = wordResults.filter((item) => item.isCorrect).length;
    if (correctCount === wordResults.length) return "좋음";
    if (correctCount === 0) return "보완 필요";
    return "중간";
}

function getPronunciationSummary(wordResults: PronunciationResultItem[]) {
    if (wordResults.length === 0) return "발음 분석 결과가 아직 충분하지 않아요.";
    const incorrectItem = wordResults.find((item) => !item.isCorrect);
    if (!incorrectItem) return "전체적으로 발음이 정확하고 자연스럽습니다.";
    return incorrectItem.feedback[0]?.content ?? "일부 단어의 발음을 다시 점검해 보세요.";
}

export default function ConversationPage() {
    const [view, setView] = useState<ViewState>("group");
    const [selectedGroup, setSelectedGroup] = useState<GroupId | null>(null);
    const [selectedScenario, setSelectedScenario] = useState<ScenarioItem | null>(null);
    const [showHint, setShowHint] = useState(false);
    const [isFetchingScenario, setIsFetchingScenario] = useState(false);
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [isShowingEvaluationComplete, setIsShowingEvaluationComplete] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [analysisResult, setAnalysisResult] = useState<ConversationAnalysisCompletedResult | null>(null);
    const [nextQuestionForRequest, setNextQuestionForRequest] = useState<string | null>(null);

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
    const contextGrade = (analysisResult?.contextEvaluation.grade as FeedbackLevel | undefined) ?? "중간";
    const pronunciationGrade = useMemo(() => getPronunciationGrade(pronunciationResults), [pronunciationResults]);
    const pronunciationSummary = useMemo(() => getPronunciationSummary(pronunciationResults), [pronunciationResults]);

    const resetEvaluationState = () => {
        setEvaluationError("");
        setEvaluationStatusText("");
        setIsEvaluating(false);
        setIsShowingEvaluationComplete(false);
        setAnalysisResult(null);
    };

    const resetPracticeUi = () => {
        setShowHint(false);
        resetRecorder();
        resetEvaluationState();
    };

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "회화 답변을 텍스트로 정리하고 있어요.";
        if (status === "EVALUATING") return "발음과 맥락을 평가하고 있어요.";
        if (status === "DONE") return "회화 분석이 완료됐어요.";
        return "회화 분석 결과를 불러오고 있어요.";
    };

    const loadScenario = async (groupId: GroupId) => {
        setIsFetchingScenario(true);
        try {
            const response = await createConversationSession(groupById[groupId].groupLabel);
            setSelectedGroup(groupId);
            setSelectedScenario(createScenarioFromApi(groupId, response.sessionId, response.question));
            setNextQuestionForRequest(null);
            resetPracticeUi();
            setView("practice");
        } catch (error) {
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
        setShowHint(false);
        setView("practice");
    };

    const handleBackToGroup = () => {
        resetPracticeUi();
        setSelectedScenario(null);
        setNextQuestionForRequest(null);
        setView("group");
    };

    const handleMoveToNextQuestion = () => {
        if (!selectedScenario || !analysisResult?.nextQuestion) return;
        setSelectedScenario({ ...selectedScenario, prompt: analysisResult.nextQuestion });
        handleRetryRecording();
        resetEvaluationState();
        setShowHint(false);
        setView("practice");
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

        try {
            const requestResponse = await requestConversationAnalysis(
                selectedScenario.sessionId,
                recordedAudioBlob,
                recordedFileLabel,
                nextQuestionForRequest ?? undefined,
            );
            setEvaluationStatusText("회화 분석 결과를 불러오고 있어요.");

            const finalResult = await pollConversationAnalysis(requestResponse.jobId, {
                onProgress: (status) => {
                    setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });

            setEvaluationStatusText("회화 분석이 완료됐어요.");
            setIsShowingEvaluationComplete(true);
            await new Promise((resolve) => window.setTimeout(resolve, FEEDBACK_TRANSITION_DELAY_MS));

            handleConfirmRecording();
            setAnalysisResult(finalResult);
            setNextQuestionForRequest(finalResult.nextQuestion);
            setIsShowingEvaluationComplete(false);
            setView("result");
        } catch (error) {
            const message = error instanceof Error ? error.message : "회화 분석 중 오류가 발생했어요.";
            setEvaluationError(message);
            setIsShowingEvaluationComplete(false);
        } finally {
            setIsEvaluating(false);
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
                                    <div className="mb-4 inline-flex rounded-full bg-[var(--color-brown-100)] px-3 py-1 text-sm font-bold text-[var(--color-brown-400)]">{group.groupLabel}</div>
                                    <p className="mb-3 text-lg font-bold text-[var(--color-text-primary)]">{group.title}</p>
                                    <p className="text-sm leading-7 text-[var(--color-text-secondary)]">{group.description}</p>
                                </button>
                            ))}
                        </div>
                    </section>
                )}

                {view === "practice" && selectedScenario && (
                    <section className="space-y-6 py-8">
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
                            <div className="flex flex-wrap items-center justify-center gap-3">
                                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                                <Button
                                    variant="outline"
                                    onClick={() => void handleAnotherScenario()}
                                    disabled={isFetchingScenario || isEvaluating}
                                    className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                                >
                                    {isFetchingScenario ? "불러오는 중..." : "다른 상황 보기"}
                                </Button>
                            </div>
                        </div>

                        <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                            <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
                            <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
                        </div>

                        <div className="grid min-h-[420px] gap-6 md:grid-cols-[0.9fr_1.1fr]">
                            <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10">
                                <div className="rounded-[24px] bg-transparent px-4 py-2">
                                    <Mascot mood="encouraging" size="lg" className="scale-[1.2]" />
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
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
                            <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                        </div>

                        <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                            <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
                            <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
                        </div>

                        <div className="grid gap-6 md:grid-cols-[0.9fr_1.1fr]">
                            <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10 text-center">
                                <Mascot mood="happy" size="lg" className="scale-[1.2]" />
                                <div className="mt-8 flex flex-wrap justify-center gap-3">
                                    <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[contextGrade]}`}>맥락 {contextGrade}</span>
                                    <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[pronunciationGrade]}`}>발음 {pronunciationGrade}</span>
                                </div>
                            </div>

                            <div className="space-y-5 rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                                <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-6">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">내가 말한 문장</p>
                                    <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{analysisResult.userAnswer}</p>
                                </div>

                                <div className="grid gap-3 sm:grid-cols-2">
                                    <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">맥락 점수</p>
                                        <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{analysisResult.contextEvaluation.score}점</p>
                                    </div>
                                    <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 요약</p>
                                        <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{pronunciationGrade}</p>
                                    </div>
                                </div>

                                <div className="rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">총평</p>
                                    <p className="mt-3 text-sm leading-7 text-[var(--color-text-primary)]">{analysisResult.contextEvaluation.feedback}</p>

                                    <div className="mt-5">
                                        <Button variant="outline" onClick={() => setShowHint((prev) => !prev)} className="gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]">
                                            <Lightbulb className="h-4 w-4" />
                                            발음 팁 보기
                                        </Button>
                                        {showHint ? <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">{pronunciationSummary}</p> : null}
                                    </div>
                                </div>

                                {pronunciationResults.length > 0 ? (
                                    <div className="space-y-2">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">단어별 발음 결과</p>
                                        <PronunciationResultList results={pronunciationResults} />
                                    </div>
                                ) : null}

                                {analysisResult.nextQuestion ? (
                                    <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-5">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">다음 질문</p>
                                        <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{analysisResult.nextQuestion}</p>
                                    </div>
                                ) : null}

                                <div className="flex flex-wrap gap-3">
                                    <Button onClick={handleRetry} className="bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                                        다시 연습하기
                                    </Button>
                                    {analysisResult.nextQuestion ? (
                                        <Button variant="outline" onClick={handleMoveToNextQuestion} className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]">
                                            다음 질문으로
                                        </Button>
                                    ) : null}
                                    <Button variant="outline" onClick={handleBackToGroup} className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]">
                                        처음으로
                                    </Button>
                                </div>
                            </div>
                        </div>
                    </section>
                )}
            </main>
        </div>
    );
}

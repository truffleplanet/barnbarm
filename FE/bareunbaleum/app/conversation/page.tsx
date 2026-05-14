"use client";

import { useMemo, useState } from "react";
import { Lightbulb } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";
import { showErrorToast } from "@/lib/toast";
import { createConversationSession } from "@/features/conversation/api/create-conversation-api";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { ProgressBar } from "@/features/pronunciation/components/progress-bar";
import { RecordButton } from "@/features/pronunciation/components/record-button";

type FeedbackLevel = "좋음" | "보통" | "보완 필요";
type ViewState = "group" | "practice" | "result";
type ConversationCategory = "SHOPPING" | "EMERGENCY" | "DIRECTIONS" | "TRANSPORTATION" | "MEDICAL" | "ACCOMMODATION" | "BANKING" | "WORK_AND_SCHOOL" | "LEISURE";
type GroupId = "shopping" | "emergency" | "directions" | "transportation" | "medical" | "accommodation" | "banking" | "work_and_school" | "leisure";

type PracticeFeedback = {
    userAnswer: string;
    context: FeedbackLevel;
    pronunciation: FeedbackLevel;
    summary: string;
    tip?: string;
};

type PracticeStep = {
    sentence: string;
    phonetic: string;
};

type ScenarioTemplate = {
    groupId: GroupId;
    groupLabel: ConversationCategory;
    title: string;
    description: string;
    exampleAnswer: string;
    phonetic: string;
    feedback: PracticeFeedback;
    steps?: PracticeStep[];
};

type ScenarioItem = ScenarioTemplate & {
    id: string;
    prompt: string;
    sessionId: number;
};

const groups: ScenarioTemplate[] = [
    {
        groupId: "shopping",
        groupLabel: "SHOPPING",
        title: "쇼핑/구매",
        description: "음식 주문, 물건 구매, 환불, 가격 문의, 흥정 등 소비 활동과 관련된 상황을 연습합니다.",
        exampleAnswer: "아이스 아메리카노 한 잔 주세요.",
        phonetic: "[아이스 아메리카노 한 잔 주세요]",
        feedback: {
            userAnswer: "아메리카노 하나 주세요.",
            context: "좋음",
            pronunciation: "좋음",
            summary: "주문 상황에 잘 맞는 표현입니다. 수량과 메뉴가 분명하게 전달됐습니다.",
            tip: "'한 잔 주세요'를 함께 쓰면 더 자연스럽게 들립니다.",
        },
        steps: [
            { sentence: "아메리카노", phonetic: "[아메리카노]" },
            { sentence: "한 잔 주세요", phonetic: "[한 잔 주세요]" },
            { sentence: "아이스 아메리카노 한 잔 주세요.", phonetic: "[아이스 아메리카노 한 잔 주세요]" },
        ],
    },
    {
        groupId: "emergency",
        groupLabel: "EMERGENCY",
        title: "응급/긴급상황",
        description: "화재 신고, 응급실 방문, CPR 요청, 사고 신고 등 위험하거나 긴급한 상황을 다룹니다.",
        exampleAnswer: "여기 사람이 쓰러졌어요. 빨리 도와주세요.",
        phonetic: "[여기 사람이 쓰러졌어요. 빨리 도와주세요.]",
        feedback: {
            userAnswer: "사람이 쓰러졌어요. 도와주세요.",
            context: "좋음",
            pronunciation: "보통",
            summary: "긴급 상황에서 핵심 정보가 잘 전달됐습니다. 조금 더 또렷하게 말하면 더 좋습니다.",
            tip: "장소를 함께 말하면 구조 요청에 더 도움이 됩니다.",
        },
    },
    {
        groupId: "directions",
        groupLabel: "DIRECTIONS",
        title: "길 묻기/위치 안내",
        description: "길 찾기, 위치 확인, 교통수단 경로 문의 등 장소와 이동 경로를 묻는 상황 중심입니다.",
        exampleAnswer: "실례합니다. 지하철역이 어디에 있나요?",
        phonetic: "[실례합니다. 지하철역이 어디에 있나요?]",
        feedback: {
            userAnswer: "지하철역 어디예요?",
            context: "좋음",
            pronunciation: "좋음",
            summary: "간단하고 자연스럽게 위치를 묻는 표현입니다.",
            tip: "'실례합니다'를 앞에 붙이면 더 공손한 표현이 됩니다.",
        },
    },
    {
        groupId: "transportation",
        groupLabel: "TRANSPORTATION",
        title: "교통/이동수단",
        description: "버스, 지하철, 택시, 기차, 비행기 등 다양한 교통수단 이용 중 대화를 연습합니다.",
        exampleAnswer: "서울역까지 가 주세요.",
        phonetic: "[서울역까지 가 주세요]",
        feedback: {
            userAnswer: "서울역 가 주세요.",
            context: "좋음",
            pronunciation: "좋음",
            summary: "이동 목적지가 분명하게 전달됐습니다. '까지'를 넣으면 더 자연스럽습니다.",
            tip: "교통 상황을 묻고 싶다면 '얼마나 걸릴까요?'를 이어서 말해 보세요.",
        },
    },
    {
        groupId: "medical",
        groupLabel: "MEDICAL",
        title: "의료/병원",
        description: "병원 접수, 증상 설명, 약 문의, 예약 변경 등 의료 서비스 이용 상황을 다룹니다.",
        exampleAnswer: "배가 아프고 속이 메스꺼워요.",
        phonetic: "[배가 아프고 속이 메스꺼워요]",
        feedback: {
            userAnswer: "배가 아파요.",
            context: "좋음",
            pronunciation: "좋음",
            summary: "핵심 증상은 잘 전달됐습니다. 추가 증상을 함께 말하면 더 정확합니다.",
            tip: "언제부터 아팠는지도 함께 말하면 진료에 도움이 됩니다.",
        },
    },
    {
        groupId: "accommodation",
        groupLabel: "ACCOMMODATION",
        title: "숙박",
        description: "호텔 체크인, 객실 문제, 와이파이 문의, 체크아웃 등 숙박 관련 상황을 포함합니다.",
        exampleAnswer: "김민수 이름으로 예약했는데 체크인하고 싶어요.",
        phonetic: "[김민수 이름으로 예약했는데 체크인하고 싶어요]",
        feedback: {
            userAnswer: "예약했는데 체크인할게요.",
            context: "보통",
            pronunciation: "좋음",
            summary: "체크인 의도는 전달됐지만 예약자 이름이 빠져 있어 정보가 조금 부족합니다.",
            tip: "이름이나 예약 번호를 함께 말하면 더 매끄럽습니다.",
        },
    },
    {
        groupId: "banking",
        groupLabel: "BANKING",
        title: "은행/금융",
        description: "계좌 개설, 카드 분실, 송금, 환전, 대출 상담 등 금융 서비스 이용 상황을 다룹니다.",
        exampleAnswer: "여기서 달러를 원화로 환전할 수 있나요?",
        phonetic: "[여기서 달러를 원화로 환전할 수 있나요?]",
        feedback: {
            userAnswer: "환전 돼요?",
            context: "보통",
            pronunciation: "좋음",
            summary: "의도는 전달되지만 통화 종류를 말하면 더 정확한 표현이 됩니다.",
            tip: "'달러를 원화로'처럼 바꾸려는 통화를 함께 말해 보세요.",
        },
    },
    {
        groupId: "work_and_school",
        groupLabel: "WORK_AND_SCHOOL",
        title: "직장/학교",
        description: "회사 업무, 회의, 면접, 교수 및 동료와의 소통 등 직장과 학교 생활을 연습합니다.",
        exampleAnswer: "죄송하지만 회의 시간을 오후로 변경할 수 있을까요?",
        phonetic: "[죄송하지만 회의 시간을 오후로 변경할 수 있을까요?]",
        feedback: {
            userAnswer: "회의 시간 바꿀 수 있나요?",
            context: "좋음",
            pronunciation: "좋음",
            summary: "업무 상황에서 자연스럽게 사용할 수 있는 요청입니다.",
            tip: "이유를 짧게 덧붙이면 더 설득력 있게 들립니다.",
        },
    },
    {
        groupId: "leisure",
        groupLabel: "LEISURE",
        title: "여가/취미",
        description: "영화, 운동, 캠핑, 독서 모임, 취미 활동 등 여가 생활과 관련된 대화를 다룹니다.",
        exampleAnswer: "이번 주말에 같이 영화 보러 갈래?",
        phonetic: "[이번 주말에 같이 영화 보러 갈래?]",
        feedback: {
            userAnswer: "주말에 영화 볼래?",
            context: "좋음",
            pronunciation: "좋음",
            summary: "친구에게 가볍게 제안하는 자연스러운 표현입니다.",
            tip: "보고 싶은 영화 제목까지 말하면 대화가 더 이어지기 쉽습니다.",
        },
    },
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
    보통: "bg-[#fff3df] text-[#c07b1f]",
    "보완 필요": "bg-[#fdeaea] text-[#d45c5c]",
};

function createScenarioFromApi(groupId: GroupId, sessionId: number, question: string): ScenarioItem {
    const template = groupById[groupId];

    return {
        ...template,
        id: `${groupId}-${sessionId}`,
        prompt: question,
        sessionId,
    };
}

export default function ConversationPage() {
    const [view, setView] = useState<ViewState>("group");
    const [selectedGroup, setSelectedGroup] = useState<GroupId | null>(null);
    const [selectedScenario, setSelectedScenario] = useState<ScenarioItem | null>(null);
    const [currentPracticeIndex, setCurrentPracticeIndex] = useState(0);
    const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle");
    const [showHint, setShowHint] = useState(false);
    const [isFetchingScenario, setIsFetchingScenario] = useState(false);

    const practiceItems = useMemo(() => {
        if (!selectedScenario) return [];
        return selectedScenario.steps ?? [{ sentence: selectedScenario.exampleAnswer, phonetic: selectedScenario.phonetic }];
    }, [selectedScenario]);

    const currentPracticeItem = practiceItems[currentPracticeIndex] ?? null;

    const resetPracticeUi = () => {
        setCurrentPracticeIndex(0);
        setRecordingState("idle");
        setShowHint(false);
    };

    const loadScenario = async (groupId: GroupId) => {
        setIsFetchingScenario(true);

        try {
            const response = await createConversationSession(groupById[groupId].groupLabel);
            setSelectedGroup(groupId);
            setSelectedScenario(createScenarioFromApi(groupId, response.sessionId, response.question));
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

    const handleRecord = () => {
        if (recordingState === "idle") {
            setRecordingState("recording");
            return;
        }

        if (recordingState === "recording") {
            setRecordingState("complete");
            setView("result");
        }
    };

    const handleRetry = () => {
        setRecordingState("idle");
        setShowHint(false);
        setView("practice");
    };

    const handleNextStep = () => {
        if (currentPracticeIndex < practiceItems.length - 1) {
            setCurrentPracticeIndex((prev) => prev + 1);
            setRecordingState("idle");
            setShowHint(false);
            setView("practice");
            return;
        }

        setView("group");
        setSelectedScenario(null);
        resetPracticeUi();
    };

    const handleAnotherScenario = async () => {
        if (!selectedGroup) {
            setView("group");
            return;
        }

        await loadScenario(selectedGroup);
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
                            <p className="mx-auto max-w-3xl text-sm leading-7 text-[var(--color-text-secondary)]">카테고리를 선택하면 해당 회화 질문을 서버에서 바로 받아와 연습할 수 있습니다.</p>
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

                {view === "practice" && selectedScenario && currentPracticeItem && (
                    <section className="space-y-6 py-8">
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
                            <div className="flex flex-wrap items-center justify-center gap-3">
                                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                                <Button
                                    variant="outline"
                                    onClick={() => void handleAnotherScenario()}
                                    disabled={isFetchingScenario}
                                    className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                                >
                                    {isFetchingScenario ? "불러오는 중..." : "다른 상황 보기"}
                                </Button>
                            </div>
                        </div>

                        {practiceItems.length > 1 ? <ProgressBar current={currentPracticeIndex + 1} total={practiceItems.length} /> : null}

                        <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                            <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
                            <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)] font-pretendard">{selectedScenario.prompt}</p>
                        </div>

                        <div className="grid min-h-[360px] gap-6 md:grid-cols-[0.9fr_1.1fr]">
                            <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10">
                                <div className="rounded-[24px] bg-transparent px-4 py-2">
                                    <Mascot mood="encouraging" size="lg" className="scale-[1.2]" />
                                </div>
                            </div>

                            <div className="flex flex-col rounded-[28px] border border-[var(--color-border)] bg-white px-8 py-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                                <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 분석 결과</p>

                                <div className="flex flex-1 flex-col items-center justify-center rounded-[24px] px-6 py-4 text-center">
                                    <p className="mb-8 text-2xl font-bold text-[var(--color-brown-400)]">녹음 버튼을 눌러 연습해 보세요</p>
                                    <AudioVisualizer active={recordingState === "recording"} className="mb-6 max-w-md" />
                                    <RecordButton
                                        state={recordingState}
                                        onClick={handleRecord}
                                        size="lg"
                                        className="h-24 w-24 rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-300)]"
                                    />
                                    <p className="mt-8 text-lg font-bold text-[var(--color-brown-400)]">{recordingState === "recording" ? "녹음 중..." : "마이크 버튼을 눌러 녹음을 시작하세요"}</p>
                                </div>
                            </div>
                        </div>
                    </section>
                )}

                {view === "result" && selectedScenario && (
                    <section className="space-y-6 py-8">
                        <div className="space-y-3 text-center">
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
                            <div className="flex flex-wrap items-center justify-center gap-3">
                                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                                <Button
                                    variant="outline"
                                    onClick={() => void handleAnotherScenario()}
                                    disabled={isFetchingScenario}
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

                        <div className="grid gap-6 md:grid-cols-[0.9fr_1.1fr]">
                            <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10 text-center">
                                <Mascot mood="happy" size="lg" className="scale-[1.2]" />
                                <div className="mt-8 flex flex-wrap justify-center gap-3">
                                    <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[selectedScenario.feedback.context]}`}>
                                        맥락 {selectedScenario.feedback.context}
                                    </span>
                                    <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[selectedScenario.feedback.pronunciation]}`}>
                                        발음 {selectedScenario.feedback.pronunciation}
                                    </span>
                                </div>
                            </div>

                            <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                                <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-6">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">내가 말한 문장</p>
                                    <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.userAnswer}</p>
                                </div>

                                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                                    <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">맥락</p>
                                        <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.context}</p>
                                    </div>
                                    <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음</p>
                                        <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.pronunciation}</p>
                                    </div>
                                </div>

                                <div className="mt-5 rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6">
                                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">총평</p>
                                    <p className="mt-3 text-sm leading-7 text-[var(--color-text-primary)]">{selectedScenario.feedback.summary}</p>

                                    {selectedScenario.feedback.tip ? (
                                        <div className="mt-5">
                                            <Button variant="outline" onClick={() => setShowHint((prev) => !prev)} className="gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]">
                                                <Lightbulb className="h-4 w-4" />
                                                표현 팁 보기
                                            </Button>
                                            {showHint ? <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">{selectedScenario.feedback.tip}</p> : null}
                                        </div>
                                    ) : null}
                                </div>

                                <div className="mt-6 flex flex-wrap gap-3">
                                    <Button onClick={handleRetry} className="bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                                        다시 연습하기
                                    </Button>
                                    <Button variant="outline" onClick={handleNextStep} className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]">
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

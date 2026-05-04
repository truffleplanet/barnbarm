"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2, ChevronDown, RotateCcw } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer";
import { ProgressBar } from "@/features/pronunciation/components/progress-bar";
import { RecordButton } from "@/features/pronunciation/components/record-button";
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button";

type ScreenMode = "category" | "intro" | "practice" | "review" | "quizIntro" | "quiz" | "result" | "final";

type QuizScope = "type" | "full";

type PronunciationType = {
    id: string;
    label: string;
    summary: string;
    description: string;
    examples: string[];
    available: boolean;
};

type PracticeItem = {
    word: string;
    pronunciation: string;
    userPronunciation: string;
    analysisText: string;
    correction: {
        original: string;
        corrected: string;
        explanation: string;
    };
};

type PracticeReview = {
    isCorrect: boolean;
    word: string;
    correctPronunciation: string;
    userPronunciation: string;
    analysisText: string;
    correction: {
        original: string;
        corrected: string;
        explanation: string;
    };
};

type QuizItem = {
    word: string;
    answer: string;
    options: string[];
    typeLabel?: string;
};

type LearningSnapshot = {
    mode: ScreenMode;
    quizScope: QuizScope;
    currentQuizIndex: number;
    correctAnswers: number;
    incorrectAnswers: number;
    fullQuizWrongCounts: Record<string, number>;
    quizCompleted: boolean;
};

const STORAGE_KEY = "pronunciation-full-quiz-progress";

const pronunciationTypes: PronunciationType[] = [
    {
        id: "h-deletion",
        label: "ㅎ탈락",
        summary: "뒤에 오는 소리에 따라 ㅎ 소리가 약해지거나 사라지는 발음 변화예요.",
        description: "ㅎ탈락 학습 콘텐츠는 준비 중입니다.",
        examples: ["좋아[조아]"],
        available: false,
    },
    {
        id: "aspiration",
        label: "격음화",
        summary: "이어 말할 때 일부 자음이 더 센 거센소리로 바뀌는 발음 변화예요.",
        description: "격음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["잡히다[자피다]"],
        available: false,
    },
    {
        id: "double-final",
        label: "겹받침",
        summary: "받침이 두 개인 글자에서 실제 소리가 달라지는 발음 규칙이에요.",
        description: "겹받침 학습 콘텐츠는 준비 중입니다.",
        examples: ["읽다[익따]"],
        available: false,
    },
    {
        id: "fortis",
        label: "경음화",
        summary: "일부 자음이 된소리로 강하게 바뀌는 발음 변화예요.",
        description: "경음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["학교[학꾜]"],
        available: false,
    },
    {
        id: "palatalization",
        label: "구개음화",
        summary: "일부 소리가 이 계열 소리를 만나 ㅈ이나 ㅊ처럼 바뀌는 발음 변화예요.",
        description: "구개음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["같이[가치]"],
        available: false,
    },
    {
        id: "nasalization",
        label: "비음화",
        summary: "자음이 ㄴ, ㅁ 같은 코소리로 바뀌는 발음 변화예요.",
        description: "비음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["국물[궁물]"],
        available: false,
    },
    {
        id: "n-insertion",
        label: "사잇소리 ㄴ 첨가",
        summary: "발음을 쉽게 하기 위해 숨어 있던 ㄴ 소리가 덧나는 발음 변화예요.",
        description: "사잇소리 ㄴ 첨가 학습 콘텐츠는 준비 중입니다.",
        examples: ["색연필[생년필]"],
        available: false,
    },
    {
        id: "liaison",
        label: "연음",
        summary: "앞 음절 받침이 뒤 음절 첫소리와 이어져 발음되는 규칙이에요.",
        description: "연음 학습 콘텐츠는 준비 중입니다.",
        examples: ["꽃을[꼬츨]"],
        available: false,
    },
    {
        id: "liquidization",
        label: "유음화",
        summary: "ㄴ과 ㄹ이 서로 영향을 주어 ㄹ처럼 소리 나는 발음 변화예요.",
        description: "유음화는 ㄴ과 ㄹ이 만나 한쪽 또는 양쪽이 ㄹ 소리로 바뀌는 발음 변화예요.",
        examples: ["신라[실라]", "난로[날로]"],
        available: true,
    },
];

const liquidizationPractice: PracticeItem[] = [
    {
        word: "신라",
        pronunciation: "[실라]",
        userPronunciation: "신라",
        analysisText: "유음화를 적용하면 [실라]로 더 자연스럽게 들려요.",
        correction: {
            original: "신라",
            corrected: "실라",
            explanation: "ㄴ과 ㄹ이 만나 ㄹ 소리가 강해져 [실라]로 들려요.",
        },
    },
    {
        word: "난로",
        pronunciation: "[날로]",
        userPronunciation: "난로",
        analysisText: "난로는 [날로]로 이어 읽으면 더 정확해요.",
        correction: {
            original: "난로",
            corrected: "날로",
            explanation: "ㄴ이 뒤의 ㄹ 영향을 받아 [날로]로 발음돼요.",
        },
    },
    {
        word: "논리",
        pronunciation: "[놀리]",
        userPronunciation: "논니",
        analysisText: "논리는 유음화를 적용해 [놀리]로 읽으면 더 정확해요.",
        correction: {
            original: "논니",
            corrected: "놀리",
            explanation: "ㄴ과 ㄹ이 이어질 때 유음화가 일어나 [놀리]가 돼요.",
        },
    },
    {
        word: "권력",
        pronunciation: "[궐력]",
        userPronunciation: "권녁",
        analysisText: "권력은 [궐력]처럼 읽어야 유음화가 잘 드러나요.",
        correction: {
            original: "권녁",
            corrected: "궐력",
            explanation: "받침 ㄴ이 뒤 ㄹ의 영향을 받아 ㄹ 계열 소리로 이어져요.",
        },
    },
    {
        word: "원래",
        pronunciation: "[월래]",
        userPronunciation: "원래",
        analysisText: "원래는 [월래]로 들리도록 읽어 보세요.",
        correction: {
            original: "원래",
            corrected: "월래",
            explanation: "유음화로 인해 ㄴ 받침이 ㄹ 소리로 바뀌어 [월래]가 돼요.",
        },
    },
];

const liquidizationQuiz: QuizItem[] = [
    { word: "신라", answer: "실라", options: ["신라", "실라", "신나", "심라"] },
    { word: "난로", answer: "날로", options: ["난로", "날로", "날노", "날라"] },
    { word: "논리", answer: "놀리", options: ["논리", "놀리", "논니", "놀니"] },
];

const fullQuizQuestions: QuizItem[] = [
    { typeLabel: "유음화", word: "신라", answer: "실라", options: ["신라", "실라", "신나", "심라"] },
    { typeLabel: "격음화", word: "잡히다", answer: "자피다", options: ["잡히다", "자비다", "자피다", "자히다"] },
    { typeLabel: "겹받침", word: "읽다", answer: "익따", options: ["읽다", "일따", "익따", "익다"] },
    { typeLabel: "경음화", word: "학교", answer: "학꾜", options: ["학교", "학꾜", "하꾜", "학고"] },
    { typeLabel: "구개음화", word: "같이", answer: "가치", options: ["같이", "가티", "가치", "갇이"] },
    { typeLabel: "비음화", word: "국물", answer: "궁물", options: ["국물", "궁물", "군물", "궁울"] },
    { typeLabel: "사잇소리 ㄴ 첨가", word: "색연필", answer: "생년필", options: ["색연필", "생년필", "생연필", "색년필"] },
    { typeLabel: "연음", word: "꽃을", answer: "꼬츨", options: ["꽃을", "꼬츨", "꼬틀", "꼬슬"] },
    { typeLabel: "ㅎ탈락", word: "좋아", answer: "조아", options: ["좋아", "조아", "조하", "조와"] },
];

export default function TypesPage() {
    const [mode, setMode] = useState<ScreenMode>("category");
    const [quizScope, setQuizScope] = useState<QuizScope>("type");
    const [selectedType, setSelectedType] = useState<PronunciationType | null>(null);
    const [currentWordIndex, setCurrentWordIndex] = useState(0);
    const [currentQuizIndex, setCurrentQuizIndex] = useState(0);
    const [correctAnswers, setCorrectAnswers] = useState(0);
    const [incorrectAnswers, setIncorrectAnswers] = useState(0);
    const [fullQuizWrongCounts, setFullQuizWrongCounts] = useState<Record<string, number>>({});
    const [practiceCompleted, setPracticeCompleted] = useState(false);
    const [quizCompleted, setQuizCompleted] = useState(false);
    const [review, setReview] = useState<PracticeReview | null>(null);
    const [selectedQuizOption, setSelectedQuizOption] = useState<string | null>(null);
    const [quizFeedback, setQuizFeedback] = useState<"correct" | "incorrect" | null>(null);
    const [quizTimeLeft, setQuizTimeLeft] = useState(5);
    const [isWrongCountOpen, setIsWrongCountOpen] = useState(false);
    const [practiceRecordingState, setPracticeRecordingState] = useState<"idle" | "recording">("idle");

    const quizTimerRef = useRef<number | null>(null);
    const quizCountdownRef = useRef<number | null>(null);
    const introTimerRef = useRef<number | null>(null);

    const currentPracticeWord = liquidizationPractice[currentWordIndex];
    const quizQuestions = quizScope === "full" ? fullQuizQuestions : liquidizationQuiz;
    const currentQuizQuestion = quizQuestions[currentQuizIndex];

    const overallScore = useMemo(() => correctAnswers * 10, [correctAnswers]);
    const finalScore = useMemo(() => 21 + correctAnswers, [correctAnswers]);
    const weakestType = Object.entries(fullQuizWrongCounts).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "유음화";

    useEffect(() => {
        return () => {
            if (quizTimerRef.current) window.clearTimeout(quizTimerRef.current);
            if (quizCountdownRef.current) window.clearInterval(quizCountdownRef.current);
            if (introTimerRef.current) window.clearTimeout(introTimerRef.current);
        };
    }, []);

    useEffect(() => {
        if (mode !== "quizIntro") return;

        return;
    }, [mode]);

    useEffect(() => {
        if (mode !== "quiz" || selectedQuizOption !== null) return;

        setQuizTimeLeft(5);
        quizCountdownRef.current = window.setInterval(() => {
            setQuizTimeLeft((prev) => {
                if (prev <= 1) {
                    if (quizCountdownRef.current) window.clearInterval(quizCountdownRef.current);
                    handleQuizTimeout();
                    return 0;
                }
                return prev - 1;
            });
        }, 1000);

        return () => {
            if (quizCountdownRef.current) window.clearInterval(quizCountdownRef.current);
        };
    }, [mode, currentQuizIndex, selectedQuizOption]);

    const saveFullQuizProgress = (snapshot: LearningSnapshot) => {
        if (typeof window === "undefined") return;
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
    };

    const clearFullQuizProgress = () => {
        if (typeof window === "undefined") return;
        window.localStorage.removeItem(STORAGE_KEY);
    };

    useEffect(() => {
        if (quizScope !== "full") return;
        saveFullQuizProgress({
            mode,
            quizScope,
            currentQuizIndex,
            correctAnswers,
            incorrectAnswers,
            fullQuizWrongCounts,
            quizCompleted,
        });
    }, [mode, quizScope, currentQuizIndex, correctAnswers, incorrectAnswers, fullQuizWrongCounts, quizCompleted]);

    const resetTransientQuizState = () => {
        if (quizTimerRef.current) window.clearTimeout(quizTimerRef.current);
        if (quizCountdownRef.current) window.clearInterval(quizCountdownRef.current);
        if (introTimerRef.current) window.clearTimeout(introTimerRef.current);
        setSelectedQuizOption(null);
        setQuizFeedback(null);
        setQuizTimeLeft(5);
        setPracticeRecordingState("idle");
    };

    const resetLearningFlow = (nextMode: ScreenMode = "category") => {
        resetTransientQuizState();
        setMode(nextMode);
        setQuizScope("type");
        setCurrentWordIndex(0);
        setCurrentQuizIndex(0);
        setCorrectAnswers(0);
        setIncorrectAnswers(0);
        setFullQuizWrongCounts({});
        setPracticeCompleted(false);
        setQuizCompleted(false);
        setReview(null);
        setIsWrongCountOpen(false);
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

        if (mode === "practice" || mode === "review" || mode === "quizIntro" || mode === "quiz") {
            resetTransientQuizState();
            setMode("intro");
            return;
        }

        if (mode === "result" || mode === "final") {
            setMode("category");
        }
    };

    const handleStartPractice = () => {
        resetTransientQuizState();
        setCurrentWordIndex(0);
        setPracticeCompleted(false);
        setReview(null);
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
            setPracticeCompleted(true);
            setReview(null);
            setMode("quizIntro");
            return;
        }

        setCurrentWordIndex((prev) => prev + 1);
        setReview(null);
        setMode("practice");
    };

    const handleRetryWord = () => {
        setReview(null);
        setMode("practice");
    };

    const handleStartQuiz = () => {
        resetTransientQuizState();
        setMode("quiz");
    };

    const moveToNextQuizStep = () => {
        const isLastQuiz = currentQuizIndex === quizQuestions.length - 1;
        resetTransientQuizState();

        if (isLastQuiz) {
            setQuizCompleted(true);
            setMode("result");
            return;
        }

        setCurrentQuizIndex((prev) => prev + 1);
    };

    const countFullQuizWrong = () => {
        if (quizScope !== "full" || !currentQuizQuestion.typeLabel) return;
        setFullQuizWrongCounts((prev) => ({
            ...prev,
            [currentQuizQuestion.typeLabel!]: (prev[currentQuizQuestion.typeLabel!] ?? 0) + 1,
        }));
    };

    const handleQuizSelect = (option: string) => {
        if (selectedQuizOption) return;
        if (quizCountdownRef.current) window.clearInterval(quizCountdownRef.current);

        const isCorrect = option === currentQuizQuestion.answer;
        setSelectedQuizOption(option);
        setQuizFeedback(isCorrect ? "correct" : "incorrect");
        setCorrectAnswers((prev) => prev + (isCorrect ? 1 : 0));
        setIncorrectAnswers((prev) => prev + (isCorrect ? 0 : 1));
        if (!isCorrect) countFullQuizWrong();

        quizTimerRef.current = window.setTimeout(moveToNextQuizStep, 2000);
    };

    const handleQuizTimeout = () => {
        if (selectedQuizOption !== null) return;
        setSelectedQuizOption("__timeout__");
        setQuizFeedback("incorrect");
        setIncorrectAnswers((prev) => prev + 1);
        countFullQuizWrong();
        quizTimerRef.current = window.setTimeout(moveToNextQuizStep, 2000);
    };

    const handleFullQuizEntry = () => {
        resetTransientQuizState();

        if (typeof window !== "undefined") {
            const raw = window.localStorage.getItem(STORAGE_KEY);
            if (raw) {
                try {
                    const snapshot = JSON.parse(raw) as LearningSnapshot;
                    if (!snapshot.quizCompleted) {
                        setSelectedType(null);
                        setQuizScope("full");
                        setMode(snapshot.mode === "result" || snapshot.mode === "final" ? "quiz" : snapshot.mode);
                        setCurrentQuizIndex(snapshot.currentQuizIndex);
                        setCorrectAnswers(snapshot.correctAnswers);
                        setIncorrectAnswers(snapshot.incorrectAnswers);
                        setFullQuizWrongCounts(snapshot.fullQuizWrongCounts ?? {});
                        setPracticeCompleted(false);
                        setQuizCompleted(false);
                        setReview(null);
                        return;
                    }
                } catch {
                    clearFullQuizProgress();
                }
            }
        }

        setSelectedType(null);
        setQuizScope("full");
        setMode("quiz");
        setCurrentQuizIndex(0);
        setCorrectAnswers(0);
        setIncorrectAnswers(0);
        setFullQuizWrongCounts({});
        setPracticeCompleted(false);
        setQuizCompleted(false);
        setReview(null);
    };

    const renderCategoryCards = () => {
        return (
            <section className="mx-auto flex max-w-5xl flex-col gap-5 py-6">
                <div className="space-y-3 text-center">
                    <p className="text-sm font-medium text-[var(--color-brown-300)]">발음 모음</p>
                    <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">대표 발음 유형을 골라 연습해 보세요</h1>
                    <p className="mx-auto max-w-2xl text-sm text-[var(--color-text-secondary)]">발음 검색 화면과 비슷한 방식으로 듣고, 말하고, 결과를 확인할 수 있어요.</p>
                </div>

                <div className="flex justify-center">
                    <Button
                        onClick={handleFullQuizEntry}
                        className="rounded-2xl bg-[var(--color-brown-100)] px-8 py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                    >
                        전체 퀴즈
                    </Button>
                </div>

                <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                    {pronunciationTypes.map((type) => (
                        <button key={type.id} type="button" onClick={() => handleSelectType(type)} className="group text-left">
                            <div className="[perspective:1200px]">
                                <div className="relative h-28 rounded-[24px] transition-transform duration-500 [transform-style:preserve-3d] group-hover:[transform:rotateY(180deg)]">
                                    <div className="absolute inset-0 flex items-center justify-center rounded-[24px] border border-[var(--color-border)] bg-[var(--color-primary-100)] px-4 py-5 shadow-[0_12px_24px_rgba(91,58,41,0.06)] [backface-visibility:hidden]">
                                        <p className="text-center text-xl font-bold leading-7 text-[var(--color-text-primary)]">{type.label}</p>
                                    </div>
                                    <div className="absolute inset-0 rounded-[24px] border border-[var(--color-border)] bg-[var(--color-primary-200)] px-4 py-4 shadow-[0_12px_24px_rgba(91,58,41,0.06)] [backface-visibility:hidden] [transform:rotateY(180deg)]">
                                        <div className="flex h-full flex-col justify-center">
                                            <p className="text-center text-sm leading-6 text-[var(--color-text-primary)]">{type.available ? type.summary : "준비 중입니다."}</p>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </button>
                    ))}
                </div>
            </section>
        );
    };

    const renderIntro = () => {
        if (!selectedType) return null;

        return (
            <section className="mx-auto max-w-4xl space-y-6 py-6">
                <div className="flex items-center gap-3">
                    <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <span className="rounded-full bg-[var(--color-primary-300)] px-4 py-2 text-sm font-bold text-[var(--color-brown-500)]">{selectedType.label}</span>
                </div>

                <div className="grid gap-6 md:grid-cols-[1.2fr_0.8fr]">
                    <div className="rounded-[28px] border border-[var(--color-border)] bg-[var(--color-primary-100)] p-8">
                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음 규칙 설명</p>
                        <h1 className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{selectedType.label}</h1>
                        <p className="mt-5 text-lg leading-8 text-[var(--color-text-primary)]">{selectedType.description}</p>
                        <p className="mt-4 text-base text-[var(--color-text-secondary)]">예시: {selectedType.examples.join(", ")}</p>
                        <Button
                            onClick={handleStartPractice}
                            className="mt-8 rounded-2xl bg-[var(--color-primary-400)] px-8 py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]"
                        >
                            연습 시작하기
                        </Button>
                    </div>

                    <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 text-center">
                        <Mascot mood="happy" size="lg" className="mx-auto" />
                        <p className="mt-5 text-sm leading-6 text-[var(--color-text-secondary)]">검색 화면처럼 듣고 따라 말한 뒤, 분석 결과를 바로 볼 수 있어요.</p>
                    </div>
                </div>
            </section>
        );
    };

    const renderPractice = () => {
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
                            <p className="text-lg font-bold text-[var(--color-brown-400)]">가이드 듣기</p>
                        </div>
                    </div>

                    <div className="flex flex-col rounded-[28px] bg-white px-8 py-8">
                        <p className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음 분석 결과</p>

                        <div className="flex flex-1 flex-col items-center justify-center rounded-[24px] px-6 py-4 text-center">
                            <p className="mb-8 text-2xl font-bold text-[var(--color-brown-400)]">버튼을 눌러 녹음 시작</p>
                            <AudioVisualizer active={practiceRecordingState === "recording"} className="mb-6 max-w-md" />
                            <RecordButton
                                state={practiceRecordingState}
                                onClick={handlePracticeAttempt}
                                size="lg"
                                className="h-24 w-24 rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-300)]"
                            />
                            <p className="mt-8 text-lg font-bold text-[var(--color-brown-400)]">마이크를 눌러 시작하세요</p>
                        </div>
                    </div>
                </div>
            </section>
        );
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

    const renderQuizIntro = () => {
        return (
            <section className="mx-auto flex max-w-3xl flex-col items-center justify-center gap-6 py-24 text-center">
                <Mascot mood="happy" size="lg" />
                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">유음화 연습이 끝났어요!</h1>
                <p className="text-[var(--color-text-secondary)]">이제 퀴즈를 풀면서 다시 확인해 볼까요?</p>
                <Button onClick={handleStartQuiz} className="rounded-2xl bg-[var(--color-primary-400)] px-8 py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                    퀴즈 풀러 가기
                </Button>
            </section>
        );
    };

    const renderQuizIntroLegacy = () => {
        return (
            <section className="mx-auto flex max-w-3xl flex-col items-center justify-center gap-6 py-24 text-center">
                <Mascot mood="happy" size="lg" />
                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">유음화 연습이 끝났어요!</h1>
                <p className="text-[var(--color-text-secondary)]">이제 퀴즈를 풀어 볼까요?</p>
            </section>
        );
    };

    const renderQuiz = () => {
        return (
            <section className="mx-auto max-w-4xl space-y-8 py-6">
                <div className="space-y-3">
                    <p className="text-sm font-medium text-[var(--color-brown-300)]">{quizScope === "full" ? "전체 랜덤 테스트" : "랜덤 테스트"}</p>
                    <ProgressBar current={currentQuizIndex + 1} total={quizQuestions.length} />
                </div>

                <div className="rounded-[30px] border border-[var(--color-border)] bg-white p-8">
                    <div className="flex items-center justify-between gap-4">
                        <div>
                            <p className="text-sm font-medium text-[var(--color-brown-300)]">문제</p>
                            <h1 className="mt-2 text-2xl font-bold text-[var(--color-text-primary)]">다음 단어의 올바른 발음은 무엇일까요?</h1>
                        </div>
                        <span className="text-sm font-medium text-[var(--color-text-secondary)]">
                            {currentQuizIndex + 1}/{quizQuestions.length}
                        </span>
                    </div>

                    <div className="mt-5 rounded-[20px] bg-[var(--color-primary-100)] p-4">
                        <div className="flex items-center justify-between text-sm font-medium">
                            <span className="text-[var(--color-text-secondary)]">남은 시간</span>
                            <span className={quizTimeLeft <= 2 ? "text-[var(--color-error)]" : "text-[var(--color-brown-400)]"}>{quizTimeLeft}초</span>
                        </div>
                        <div className="mt-3 h-3 overflow-hidden rounded-full bg-[var(--color-brown-100)]">
                            <div className="h-full rounded-full bg-[var(--color-primary-500)] transition-[width] duration-1000" style={{ width: `${(quizTimeLeft / 5) * 100}%` }} />
                        </div>
                    </div>

                    <div className="mt-6 rounded-[24px] bg-[var(--color-primary-100)] px-6 py-8 text-center">
                        <p className="text-3xl font-bold text-[var(--color-text-primary)]">{currentQuizQuestion.word}</p>
                    </div>

                    <div className="mt-8 grid gap-4 sm:grid-cols-2">
                        {currentQuizQuestion.options.map((option) => {
                            const isChosen = selectedQuizOption === option;
                            const isAnswer = currentQuizQuestion.answer === option;
                            const showResult = selectedQuizOption !== null;

                            const stateClass = showResult
                                ? isAnswer
                                    ? "border-[var(--color-success)] bg-[#eefaf0]"
                                    : isChosen
                                      ? "border-[var(--color-error)] bg-[#fff1f1]"
                                      : "border-[var(--color-border)] bg-[var(--color-primary-100)]"
                                : "border-[var(--color-border)] bg-[var(--color-primary-100)] hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-200)]";

                            return (
                                <button
                                    key={option}
                                    type="button"
                                    onClick={() => handleQuizSelect(option)}
                                    disabled={selectedQuizOption !== null}
                                    className={`rounded-[24px] border px-6 py-8 text-center text-xl font-bold text-[var(--color-text-primary)] transition-colors ${stateClass}`}
                                >
                                    {option}
                                </button>
                            );
                        })}
                    </div>

                    {quizFeedback && (
                        <div
                            className={`mt-6 rounded-[24px] px-6 py-4 text-center text-lg font-bold ${quizFeedback === "correct" ? "bg-[#eefaf0] text-[var(--color-success)]" : "bg-[#fff1f1] text-[var(--color-error)]"}`}
                        >
                            {quizFeedback === "correct" ? "정답이에요!" : selectedQuizOption === "__timeout__" ? "시간이 초과됐어요!" : "아쉬워요!"}
                        </div>
                    )}
                </div>
            </section>
        );
    };

    const renderResult = () => {
        return (
            <section className="mx-auto flex max-w-4xl flex-col items-center gap-6 py-12 text-center">
                <div className="w-full rounded-[28px] bg-[var(--color-primary-200)] px-6 py-8">
                    <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{quizScope === "full" ? "전체 퀴즈 완료!" : "유음화 학습 완료!"}</h1>
                    <p className="mt-3 text-[var(--color-text-secondary)]">
                        총 {quizQuestions.length}문제 중 {correctAnswers}문제를 맞혔어요.
                    </p>
                </div>

                <Mascot mood={correctAnswers >= Math.ceil(quizQuestions.length / 2) ? "happy" : "neutral"} size="lg" />

                <div className="grid w-full gap-4 rounded-[28px] border border-[var(--color-border)] bg-white p-6 sm:grid-cols-3">
                    <div className="rounded-[20px] bg-[var(--color-primary-100)] px-4 py-5">
                        <p className="text-sm text-[var(--color-text-secondary)]">정답</p>
                        <p className="mt-2 text-3xl font-bold text-[var(--color-text-primary)]">{correctAnswers}</p>
                    </div>
                    <div className="rounded-[20px] bg-[var(--color-primary-100)] px-4 py-5">
                        <p className="text-sm text-[var(--color-text-secondary)]">오답</p>
                        <p className="mt-2 text-3xl font-bold text-[var(--color-text-primary)]">{incorrectAnswers}</p>
                    </div>
                    <div className="rounded-[20px] bg-[var(--color-primary-100)] px-4 py-5">
                        <p className="text-sm text-[var(--color-text-secondary)]">점수</p>
                        <p className="mt-2 text-3xl font-bold text-[var(--color-text-primary)]">{overallScore}</p>
                    </div>
                </div>

                {quizScope === "full" && Object.keys(fullQuizWrongCounts).length > 0 && (
                    <div className="w-full rounded-[28px] border border-[var(--color-border)] bg-white p-4 text-left">
                        <button
                            type="button"
                            onClick={() => setIsWrongCountOpen((prev) => !prev)}
                            className="flex w-full items-center justify-between rounded-[20px] bg-[var(--color-primary-100)] px-4 py-4 text-left"
                        >
                            <div>
                                <h2 className="text-lg font-bold text-[var(--color-text-primary)]">유형별 오답</h2>
                                <p className="text-sm text-[var(--color-text-secondary)]">눌러서 자세히 보기</p>
                            </div>
                            <ChevronDown className={`h-5 w-5 text-[var(--color-brown-400)] transition-transform ${isWrongCountOpen ? "rotate-180" : ""}`} />
                        </button>

                        {isWrongCountOpen && (
                            <div className="mt-4 grid gap-3 sm:grid-cols-2">
                                {Object.entries(fullQuizWrongCounts).map(([type, count]) => (
                                    <div key={type} className="rounded-[20px] bg-[var(--color-primary-100)] px-4 py-4">
                                        <p className="text-sm text-[var(--color-text-secondary)]">{type}</p>
                                        <p className="mt-1 text-xl font-bold text-[var(--color-text-primary)]">{count}개 틀림</p>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>
                )}

                <div className="flex w-full flex-col gap-3 sm:flex-row">
                    {quizScope === "type" ? (
                        <Button
                            onClick={() => resetLearningFlow("intro")}
                            className="flex-1 rounded-2xl bg-[var(--color-primary-400)] py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]"
                        >
                            <RotateCcw className="mr-2 h-4 w-4" />
                            다시 연습하기
                        </Button>
                    ) : (
                        <Button
                            onClick={() => {
                                clearFullQuizProgress();
                                handleFullQuizEntry();
                            }}
                            className="flex-1 rounded-2xl bg-[var(--color-primary-400)] py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]"
                        >
                            <RotateCcw className="mr-2 h-4 w-4" />
                            전체 퀴즈 다시 풀기
                        </Button>
                    )}

                    <Button
                        onClick={() => setMode("category")}
                        className="flex-1 rounded-2xl bg-[var(--color-brown-100)] py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                    >
                        다른 발음 유형 보기
                    </Button>
                    <Button
                        onClick={() => {
                            clearFullQuizProgress();
                            setMode("final");
                        }}
                        className="flex-1 rounded-2xl bg-[#ef966f] py-6 text-base font-bold text-white hover:bg-[#e7855c]"
                    >
                        {quizScope === "full" ? "최종 완료 화면 보기" : "전체 테스트로 가기"}
                    </Button>
                </div>
            </section>
        );
    };

    const renderFinal = () => {
        return (
            <section className="mx-auto flex max-w-3xl flex-col items-center gap-6 py-16 text-center">
                <Mascot mood="happy" size="lg" />
                <h1 className="text-4xl font-bold text-[var(--color-text-primary)]">수고했어요!</h1>
                <p className="text-[var(--color-text-secondary)]">오늘의 발음 학습을 모두 완료했어요.</p>

                <div className="w-full rounded-[28px] border border-[var(--color-border)] bg-white px-6 py-8">
                    <p className="text-sm text-[var(--color-text-secondary)]">총점</p>
                    <p className="mt-3 text-5xl font-bold text-[var(--color-text-primary)]">{finalScore}/30</p>
                    <p className="mt-5 text-base text-[var(--color-text-secondary)]">{weakestType}를 조금 더 연습하면 더 좋아질 거예요.</p>
                </div>

                <div className="flex w-full flex-col gap-3 sm:flex-row">
                    <Button
                        onClick={() => {
                            const liquidization = pronunciationTypes.find((type) => type.id === "liquidization") ?? null;
                            setSelectedType(liquidization);
                            resetLearningFlow("intro");
                            setSelectedType(liquidization);
                        }}
                        className="flex-1 rounded-2xl bg-[var(--color-primary-400)] py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]"
                    >
                        유음화 다시 공부하기
                    </Button>
                    <Button
                        onClick={() => setMode("category")}
                        className="flex-1 rounded-2xl bg-[var(--color-brown-100)] py-6 text-base font-bold text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                    >
                        홈으로 돌아가기
                    </Button>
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
                {mode === "quizIntro" && renderQuizIntro()}
                {mode === "quiz" && renderQuiz()}
                {mode === "result" && renderResult()}
                {mode === "final" && renderFinal()}
            </main>
        </div>
    );
}

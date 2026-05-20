"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";

import { Header } from "@/components/shared/header";
import { analyzeSpeech, correctSpeechScript, getSpeechBookmark, pollSpeechRecord, recordBookmarkRetryAttempt, requestSpeechRecord } from "@/features/speech/api/search-api";
import { SpeechResultView } from "@/features/speech/components/speech-result-view";
import { SpeechSearchView } from "@/features/speech/components/speech-search-view";
import type { DrillPair, PronunciationResultItem, SpeechBookmarkItem } from "@/features/speech/types/pronunciation-result";
import { getBookmarkRetrySnapshot } from "@/features/speech/utils/bookmark-retry-cache";
import { checkSearchInput } from "@/features/speech/utils/input-guard";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { useTTS } from "@/lib/tts/provider";
import { isAuthRequiredError } from "@/lib/api/client";
import { reportError } from "@/lib/reporter";
import { showErrorToast, showWarningToast } from "@/lib/toast";

type ViewState = "search" | "result" | "recording";

const FEEDBACK_TRANSITION_DELAY_MS = 2200;

/**
 * G-Fix: speech 결과 뷰의 currentText를 localStorage에 저장해 새로고침 시 복구.
 * pronunciationResults는 localStorage에 저장하지 않음 (사이즈가 크고 stale 허용 불가).
 * 대신 새로고침 시 currentText가 복구되면 search → result 전환을 자동으로 트리거.
 */
const SPEECH_TEXT_PERSIST_KEY = "speech_current_text";
const SPEECH_TEXT_TTL_MS = 30 * 60 * 1000; // 30분

function saveSpeechText(text: string) {
    if (typeof window === "undefined" || !text) return;
    try {
        localStorage.setItem(
            SPEECH_TEXT_PERSIST_KEY,
            JSON.stringify({ text, savedAt: Date.now() }),
        );
    } catch { /* ignore */ }
}

function loadSpeechText(): string | null {
    if (typeof window === "undefined") return null;
    try {
        const raw = localStorage.getItem(SPEECH_TEXT_PERSIST_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw) as { text: string; savedAt: number };
        if (Date.now() - parsed.savedAt > SPEECH_TEXT_TTL_MS) {
            localStorage.removeItem(SPEECH_TEXT_PERSIST_KEY);
            return null;
        }
        return parsed.text;
    } catch {
        return null;
    }
}

function clearSpeechText() {
    if (typeof window === "undefined") return;
    localStorage.removeItem(SPEECH_TEXT_PERSIST_KEY);
}

export default function SpeechPageClient() {
    const tts = useTTS();
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    const [view, setView] = useState<ViewState>("search");
    const lastSearchedQRef = useRef<string | null>(null);
    const cancelledRef = useRef(false);
    const [currentText, setCurrentText] = useState("");
    const [pronunciationText, setPronunciationText] = useState("");
    // 드래그 부분 선택 진입 전 원본 텍스트 — back 시 복원에 사용
    const [originalText, setOriginalText] = useState("");
    const [originalPronunciationText, setOriginalPronunciationText] = useState("");
    const [dragSelectedText, setDragSelectedText] = useState("");
    const [isDragApplied, setIsDragApplied] = useState(false);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [isShowingEvaluationComplete, setIsShowingEvaluationComplete] = useState(false);
    const [evaluationStatusText, setEvaluationStatusText] = useState("");
    const [evaluationError, setEvaluationError] = useState("");
    const [pronunciationResults, setPronunciationResults] = useState<PronunciationResultItem[]>([]);
    const [pronunciationDrills, setPronunciationDrills] = useState<DrillPair[]>([]);
    /**
     * P2.11 — "다시 풀기" 진입 시 채워지는 이전 북마크 snapshot.
     * 결과 화면 상단 배너에 "북마크 #N 다시 풀기 중 · 이전 발음" 형태로 노출.
     * null이면 일반(통상) 검색 흐름.
     */
    const [retryBookmark, setRetryBookmark] = useState<SpeechBookmarkItem | null>(null);
    const searchTextRef = useRef<HTMLParagraphElement | null>(null);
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

    const getEvaluationStatusText = (status: string) => {
        if (status === "TRANSCRIBING") return "녹음 내용을 텍스트로 변환하고 있어요.";
        if (status === "EVALUATING") return "발음 결과를 분석하고 있어요.";
        return "발음 분석 결과를 불러오고 있어요.";
    };

    useEffect(() => {
        return () => {
            clearSpeechText();
            cancelledRef.current = true;
        };
    }, []);


    const resetEvaluationState = () => {
        setEvaluationError("");
        setEvaluationStatusText("");
        setPronunciationResults([]);
        setPronunciationDrills([]);
        setIsEvaluating(false);
        setIsShowingEvaluationComplete(false);
    };

    const normalizeAnalyzeResult = (result: unknown, fallbackText: string) => {
        if (Array.isArray(result)) {
            return {
                items: result as PronunciationResultItem[],
                pronunciation: result.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                drills: [] as DrillPair[],
            };
        }

        if (typeof result === "object" && result !== null) {
            const candidate = result as {
                pronunciation?: string;
                items?: PronunciationResultItem[];
                results?: PronunciationResultItem[];
                wordResults?: PronunciationResultItem[];
                drills?: DrillPair[] | null;
                standardPronunciation?: string;
                userPronunciation?: string;
                feedback?: PronunciationResultItem["feedback"];
                isCorrect?: boolean;
            };

            const drills: DrillPair[] = Array.isArray(candidate.drills) ? candidate.drills : [];

            // New wire shape: { wordResults, drills? }
            if (Array.isArray(candidate.wordResults)) {
                return {
                    items: candidate.wordResults,
                    pronunciation: candidate.wordResults.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                    drills,
                };
            }

            if (Array.isArray(candidate.items)) {
                return {
                    items: candidate.items,
                    pronunciation: candidate.pronunciation ?? candidate.items.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                    drills,
                };
            }

            if (Array.isArray(candidate.results)) {
                return {
                    items: candidate.results,
                    pronunciation: candidate.pronunciation ?? candidate.results.map((item) => item.standardPronunciation).filter(Boolean).join(" "),
                    drills,
                };
            }

            if (candidate.userPronunciation && candidate.standardPronunciation) {
                return {
                    items: [
                        {
                            original: fallbackText,
                            userPronunciation: candidate.userPronunciation,
                            standardPronunciation: candidate.standardPronunciation,
                            isCorrect: candidate.isCorrect ?? false,
                            feedback: candidate.feedback ?? [],
                        },
                    ],
                    pronunciation: candidate.pronunciation ?? candidate.standardPronunciation,
                    drills,
                };
            }

            if (typeof candidate.pronunciation === "string") {
                return {
                    items: [],
                    pronunciation: candidate.pronunciation,
                    drills,
                };
            }
        }

        return {
            items: [],
            pronunciation: "",
            drills: [] as DrillPair[],
        };
    };

    // gemini-flash 기반 입력 교정(correctSpeechScript)은 사용자가 직접 새 문장을
    // 타이핑한 경우에만 가치가 있고, 다음 케이스들에서는 매 호출마다 같은 결과로
    // 수렴해 비용/지연만 늘린다:
    //   - 드래그 부분 선택 (이미 교정된 결과의 일부)
    //   - 추천/북마크/드릴 단어 클릭으로 들어오는 ?q= 자동 진입 (이미 검증된 문장)
    //   - 새로고침 후 localStorage 기반 복구
    // 위 케이스에서는 `skipCorrection=true` 로 호출해 곧바로 analyze 만 수행한다.
    const loadPronunciationForText = async (text: string, skipCorrection = false) => {
        let processedText = text;
        if (!skipCorrection) {
            const scriptResponse = await correctSpeechScript({
                inputText: text,
            });
            processedText = scriptResponse.result.processed;
        }

        const preloadGuideAudio = tts.preload(processedText).catch((error) => {
            reportError(error, { context: "speech-page", operation: "guide-tts-preload" });
        });

        const [analyzeResponse] = await Promise.all([
            analyzeSpeech({
                inputText: processedText,
            }),
            preloadGuideAudio,
        ]);
        const normalized = normalizeAnalyzeResult(analyzeResponse.result, processedText);

        return {
            processedText,
            pronunciation: normalized.pronunciation,
            results: normalized.items,
            drills: normalized.drills,
        };
    };

    const handleSearch = async (text: string, isAutoSearch = false) => {
        if (!isAutoSearch) {
            const guard = checkSearchInput(text);
            if (guard.status === "block") {
                showErrorToast(guard.message, undefined, true);
                return;
            }
            if (guard.status === "warn") {
                showWarningToast(guard.message);
                // fall through — search proceeds
            }
        }

        setIsSearching(true);
        setSearchError("");
        resetEvaluationState();

        try {
            // 자동 검색(추천/북마크/드릴 클릭/새로고침 복구)은 교정 skip — 직접 타이핑한 경우에만 correct.
            const response = await loadPronunciationForText(text, isAutoSearch);
            setCurrentText(response.processedText);
            setPronunciationText(response.pronunciation);
            setOriginalText("");
            setOriginalPronunciationText("");
            setView("result");
            setDragSelectedText("");
            setIsDragApplied(false);

            // G-Fix: 검색 성공 시 text를 localStorage에 저장 + URL에 q 파라미터 반영
            saveSpeechText(response.processedText);
            if (!isAutoSearch) {
                // URL에 q 파라미터 업데이트 (새로고침 시 복구 가능)
                const params = new URLSearchParams(searchParams.toString());
                params.set("q", response.processedText);
                router.replace(`${pathname}?${params.toString()}`, { scroll: false });
            }
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "correct" });
            // Track-P — 비로그인/세션만료는 글로벌 listener 가 dialog + toast 처리.
            // 결과 화면 inline error 까지 띄우면 중복 노출이므로 skip.
            if (isAuthRequiredError(error)) {
                setSearchError("");
                return;
            }
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "문장을 불러오는 중 오류가 발생했어요.");
        } finally {
            setIsSearching(false);
        }
    };

    // Drill word click navigates to /speech?q=<word>; pick it up on mount and
    // trigger a search automatically. Guard with a ref so it only fires once
    // per URL (StrictMode double-invoke would otherwise search twice).
    //
    // P2.11 — 오답노트 카드의 "다시 풀기"도 같은 진입점을 사용한다. URL에
    // ``from_bookmark=<id>`` 가 붙어 있으면 sessionStorage snapshot을 우선
    // 채택하고, miss 시 list API 폴백으로 채운다. 둘 다 실패해도 검색 자체는
    // 진행한다 — 배너만 안 보일 뿐.
    //
    // G-Fix: q 파라미터가 없을 때 localStorage에서 복구 시도.
    useEffect(() => {
        const q = searchParams.get("q");

        // q가 없으면 최초 진입에서만 localStorage 저장 텍스트로 결과 뷰 복구 (이미 검색한 적 있으면 skip)
        if (!q) {
            if (lastSearchedQRef.current === null) {
                const savedText = loadSpeechText();
                if (savedText) {
                    lastSearchedQRef.current = savedText;
                    void handleSearch(savedText, true);
                }
            }
            return;
        }

        // 직전 검색어와 다를 때만 검색 — 결과 화면에서 추천(drill) 단어 클릭처럼 같은 라우트로
        // q만 바뀌어도 새 검색이 트리거되도록 (이전 boolean 가드는 1회 검색 후 영구 차단됐음).
        if (lastSearchedQRef.current === q) return;
        lastSearchedQRef.current = q;

        const fromBookmarkRaw = searchParams.get("from_bookmark");
        const fromBookmarkId = fromBookmarkRaw ? Number(fromBookmarkRaw) : null;

        if (fromBookmarkId !== null && Number.isFinite(fromBookmarkId)) {
            // sessionStorage 캐시 우선 — 클릭 직전 적재된 snapshot이 있을 것.
            const cached = getBookmarkRetrySnapshot(fromBookmarkId);
            if (cached) {
                setRetryBookmark(cached);
            } else {
                // 캐시 miss (새로고침 등) — list API로 폴백.
                void (async () => {
                    try {
                        const found = await getSpeechBookmark(fromBookmarkId);
                        if (found) setRetryBookmark(found);
                    } catch (error) {
                        reportError(error, { context: "speech-page", operation: "load-retry-bookmark" });
                    }
                })();
            }
        }

        void handleSearch(q, true);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [searchParams]);

    const handleBack = () => {
        // 드래그 부분 선택이 적용된 상태라면 원래 문장으로 복원
        if (isDragApplied && originalText) {
            resetRecorder();
            setCurrentText(originalText);
            setPronunciationText(originalPronunciationText);
            setOriginalText("");
            setOriginalPronunciationText("");
            setDragSelectedText("");
            setIsDragApplied(false);
            resetEvaluationState();
            return;
        }

        resetRecorder();
        lastSearchedQRef.current = null;
        setView("search");
        setCurrentText("");
        setPronunciationText("");
        setOriginalText("");
        setOriginalPronunciationText("");
        setDragSelectedText("");
        setIsDragApplied(false);
        setSearchError("");
        setRetryBookmark(null);
        resetEvaluationState();
        // G-Fix: 검색 화면으로 돌아갈 때 localStorage 및 URL 정리
        clearSpeechText();
        const params = new URLSearchParams(searchParams.toString());
        params.delete("q");
        params.delete("from_bookmark");
        router.replace(`${pathname}${params.toString() ? `?${params.toString()}` : ""}`, { scroll: false });
    };

    const searchToDrag = async (text: string) => {
        const trimmedText = text.trim();

        if (!trimmedText) return;

        setIsSearching(true);
        setSearchError("");
        resetEvaluationState();

        try {
            // 드래그 부분 선택은 이미 교정된 문장의 일부이므로 correct 단계는 skip.
            const response = await loadPronunciationForText(trimmedText, true);

            // 드래그 진입 전 원본 텍스트 저장 (back 시 복원용)
            if (!isDragApplied) {
                setOriginalText(currentText);
                setOriginalPronunciationText(pronunciationText);
            }

            resetRecorder();
            setCurrentText(response.processedText);
            setPronunciationText(response.pronunciation);
            // pronunciationResults는 실제 녹음 평가 후에만 set한다.
            // 드래그 분석 결과를 바로 보여주면 녹음 없이 결과 화면이 되어
            // 재녹음 진입 경로가 막히므로 여기서는 set하지 않는다.
            setDragSelectedText("");
            setIsDragApplied(true);
            // G-Fix: 드래그 검색 결과도 저장
            saveSpeechText(response.processedText);
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "analyze" });
            if (isAuthRequiredError(error)) {
                setSearchError("");
                return;
            }
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "문장을 분석하는 중 오류가 발생했어요.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleTextSelect = () => {
        const selection = window.getSelection();

        if (!selection || selection.rangeCount === 0) {
            setDragSelectedText("");
            return;
        }

        const selectedText = selection.toString().trim();
        if (!selectedText) {
            setDragSelectedText("");
            return;
        }

        const range = selection.getRangeAt(0);
        const container = searchTextRef.current;

        if (!container || !container.contains(range.commonAncestorContainer)) {
            setDragSelectedText("");
            return;
        }

        setDragSelectedText(selectedText);
    };

    const clearSelectedText = () => {
        setDragSelectedText("");
        window.getSelection()?.removeAllRanges();
    };

    const handleRetryAndResetEvaluation = () => {
        handleRetryRecording();
        resetEvaluationState();
    };

    const handleGuideListen = () => {
        void tts.speak(currentText);
    };

    const handleConfirmAndEvaluateRecording = async () => {
        if (!recordedAudioBlob) {
            setEvaluationError("녹음 파일을 찾을 수 없어요. 다시 녹음해 주세요.");
            return;
        }

        const textToEvaluate = currentText.trim();
        if (!textToEvaluate) {
            setEvaluationError("분석할 문장이 없어요.");
            return;
        }

        setIsEvaluating(true);
        setIsShowingEvaluationComplete(false);
        setEvaluationError("");
        setEvaluationStatusText("발음 분석을 요청하고 있어요.");
        setPronunciationResults([]);

        try {
            const requestResponse = await requestSpeechRecord(textToEvaluate, recordedAudioBlob, recordedFileLabel);
            setEvaluationStatusText("발음 분석 결과를 불러오고 있어요.");

            const finalResult = await pollSpeechRecord(requestResponse.result.jobId, {
                onProgress: (status: string) => {
                    setEvaluationStatusText(getEvaluationStatusText(status));
                },
            });

            if (cancelledRef.current) return;

            setEvaluationStatusText("분석이 완료되었습니다.");
            setIsShowingEvaluationComplete(true);
            await new Promise((resolve) => window.setTimeout(resolve, FEEDBACK_TRANSITION_DELAY_MS));

            handleConfirmRecording();
            setPronunciationResults(finalResult.wordResults);
            setPronunciationDrills(finalResult.drills ?? []);
            setIsShowingEvaluationComplete(false);

            // P2.11 — 다시 풀기 모드면 PATCH /attempt 로 retry 기록.
            // 실패해도 분석 결과 노출에는 영향 없도록 best-effort.
            if (retryBookmark) {
                try {
                    const firstWord = finalResult.wordResults[0];
                    const updated = await recordBookmarkRetryAttempt(retryBookmark.id, {
                        original: retryBookmark.original,
                        standardPronunciation: retryBookmark.standardPronunciation,
                        userPronunciation: firstWord?.userPronunciation ?? "",
                        feedback: finalResult.wordResults.flatMap((w) => w.feedback ?? []),
                        phonemeResults: finalResult.wordResults.flatMap((w) => w.phonemeResults ?? []),
                        recognizedText: firstWord?.recognizedText,
                        notice: firstWord?.notice,
                    });
                    setRetryBookmark(updated);
                } catch (retryError) {
                    reportError(retryError, { context: "speech-page", operation: "retry-attempt" });
                }
            }
        } catch (error) {
            reportError(error, { context: "speech-page", operation: "poll" });
            if (isAuthRequiredError(error)) {
                setEvaluationError("");
                setIsShowingEvaluationComplete(false);
                return;
            }
            const normalizedError = error as { message?: string };
            setEvaluationError(normalizedError.message ?? "발음 분석 중 오류가 발생했어요.");
            setIsShowingEvaluationComplete(false);
        } finally {
            setIsEvaluating(false);
        }
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-4xl px-4 py-8">
                {view === "search" && <SpeechSearchView isSearching={isSearching} searchError={searchError} onSearch={handleSearch} />}

                {view === "result" && (
                    <SpeechResultView
                        currentText={currentText}
                        originalText={originalText}
                        pronunciationText={pronunciationText}
                        dragSelectedText={dragSelectedText}
                        hasRecorded={hasRecorded}
                        isDragApplied={isDragApplied}
                        isEvaluating={isEvaluating}
                        isShowingEvaluationComplete={isShowingEvaluationComplete}
                        evaluationStatusText={evaluationStatusText}
                        evaluationError={evaluationError}
                        pronunciationResults={pronunciationResults}
                        pronunciationDrills={pronunciationDrills}
                        recordingState={recordingState}
                        recordedAudioUrl={recordedAudioUrl}
                        recordedDurationMs={recordedDurationMs}
                        recordedFileLabel={recordedFileLabel}
                        recordingElapsedMs={recordingElapsedMs}
                        recordingError={recordingError}
                        retryBookmark={retryBookmark}
                        searchTextRef={searchTextRef}
                        onBack={handleBack}
                        onTextSelect={handleTextSelect}
                        onClearSelectedText={clearSelectedText}
                        onAnalyzeSelectedText={() => searchToDrag(dragSelectedText)}
                        onGuideListen={handleGuideListen}
                        onRecord={handleRecord}
                        onConfirmRecording={() => void handleConfirmAndEvaluateRecording()}
                        onRetryRecording={handleRetryAndResetEvaluation}
                        onSkip={handleBack}
                    />
                )}
            </main>
        </div>
    );
}

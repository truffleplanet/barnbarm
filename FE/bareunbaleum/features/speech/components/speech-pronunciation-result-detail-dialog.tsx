"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Lightbulb, TriangleAlert, X, RefreshCw, AlertCircle, Volume2, Mic, Square, ChevronDown, ChevronUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ArticulationGuideCard } from "@/features/articulation/components/articulation-guide-card";
import { saveSpeechBookmark } from "@/features/speech/api/search-api";
import type { DrillPair, PhonemeResult, PronunciationFeedback, PronunciationResultItem, ReadingPerformanceNotice, SpeechBookmarkRequest } from "@/features/speech/types/pronunciation-result";
import { FEEDBACK_DISPLAY_LIMIT, sortFeedbackBySeverity } from "@/features/speech/utils/feedback-display";
import { feedbackTypeToSeverity, getSeverityStyle } from "@/features/speech/utils/severity-style";
import { mapNationalCodeToL1 } from "@/features/recommendation/utils/l1-mapping";
import { peekCachedProfile } from "@/features/auth/utils/profile-cache";
import { getPlacementStatus } from "@/features/placement/api/placement-api";
import type { PlacementWeakSignature } from "@/features/placement/types/placement";
import { isAuthRequiredError } from "@/lib/api/client";
import type { NormalizedApiError } from "@/lib/api/types";
import { showErrorToast, showSuccessToast, showWarningToast } from "@/lib/toast";
import { reportWarning } from "@/lib/reporter";
import { useTTS } from "@/lib/tts/provider";
import { cn } from "@/lib/utils";

interface PronunciationResultDetailDialogProps {
    item: PronunciationResultItem | null;
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onRetry?: () => void;
    /** Utterance-level drill recommendations. Renders a practice section when non-empty. */
    drills?: DrillPair[] | null;
    /**
     * Object URL of the learner's recorded audio (Blob URL). When provided,
     * the dialog renders an A/B compare card so the user can replay their
     * recording alongside the synthesized standard reading. ``null`` /
     * ``undefined`` when no recording is available (e.g. drill drilldown
     * navigation from a different sentence).
     */
    recordedAudioUrl?: string | null;
    /**
     * P2.11 — 다시 풀기 모드의 직전 시도 발음. 본 값이 있으면 dialog 상단에
     * "이전 시도" vs "이번 시도" 비교 행이 렌더된다.
     */
    previousUserPronunciation?: string | null;
    /** P2.11 — 누적 시도 횟수. 비교 헤더의 "n번째 시도" 라벨에 사용된다. */
    attemptCount?: number | null;
}

/**
 * placement 약점 시그니처와 drill canonical/realized 음소를 비교해
 * drill 의 관련도 점수를 계산한다.
 *
 * 매칭 기준: 약점 시그니처의 음소 패턴 키워드(CODA_LIQUID→ㄹ, TENSE→경음)가
 * drill.canonical 또는 realized 에 포함되면 점수 +1.
 */
function drillRelevanceScore(drill: DrillPair, weakSignatures: PlacementWeakSignature[]): number {
    let score = 0;
    const target = `${drill.canonical} ${drill.realized}`.toLowerCase();
    for (const sig of weakSignatures) {
        const key = sig.l1Signature.toLowerCase();
        if (key.includes("coda_liquid") || key.includes("liquid")) {
            if (target.includes("ㄹ") || target.includes("r") || target.includes("l")) score += 2;
        }
        if (key.includes("tense") || key.includes("aspirat")) {
            if (target.includes("ㄲ") || target.includes("ㄸ") || target.includes("ㅃ") || target.includes("ㅉ") || target.includes("ㅆ")) score += 2;
        }
        if (key.includes("vowel")) {
            if (target.includes("vowel") || target.includes("모음")) score += 1;
        }
    }
    return score;
}

/** Map errorForm enum value → Korean caption label for posterior context. */
const ERROR_FORM_LABEL: Record<string, string> = {
    SUBSTITUTION: "치환",
    OMISSION: "탈락",
    INSERTION: "삽입",
    DISTORTION: "왜곡",
};

function toBookmarkPayload(item: PronunciationResultItem): SpeechBookmarkRequest {
    return {
        original: item.original ?? "",
        standardPronunciation: item.standardPronunciation,
        userPronunciation: item.userPronunciation,
        feedback: item.feedback,
    };
}

function getErrorMessage(error: unknown) {
    if (typeof error === "object" && error !== null && "message" in error && typeof (error as NormalizedApiError).message === "string") {
        return (error as NormalizedApiError).message;
    }
    return "오답노트 저장에 실패했어요.";
}

// ─── notice 유형별 UI ────────────────────────────────────────────────────────

interface NoticeBlockProps {
    notice: ReadingPerformanceNotice;
    onRetry?: () => void;
}

function NoticeBlock({ notice, onRetry }: NoticeBlockProps) {
    if (notice.type === "reading_performance") {
        return (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
                <div className="mb-2 flex items-center gap-2 text-amber-600">
                    <TriangleAlert className="h-4 w-4 shrink-0" />
                    <span className="text-sm font-semibold">발음이 충분히 전달되지 않았어요</span>
                </div>
                <p className="mb-3 text-sm text-amber-700">또렷이 다시 한 번 읽어 보세요.</p>
                {onRetry && (
                    <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={onRetry}
                        className="border-amber-300 bg-white text-amber-700 hover:bg-amber-100"
                    >
                        <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                        다시 녹음하기
                    </Button>
                )}
            </div>
        );
    }

    if (notice.type === "audio_off_script") {
        return (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-4">
                <div className="mb-2 flex items-center gap-2 text-red-600">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span className="text-sm font-semibold">녹음 내용이 원문과 크게 달라요</span>
                </div>
                <p className="mb-3 text-sm text-red-700">녹음을 확인해 주세요. 원문을 소리 내어 읽은 후 다시 시도해 보세요.</p>
                {onRetry && (
                    <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={onRetry}
                        className="border-red-300 bg-white text-red-700 hover:bg-red-100"
                    >
                        <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                        다시 녹음하기
                    </Button>
                )}
            </div>
        );
    }

    // 기타 알 수 없는 notice.type → message 그대로 표시
    return (
        <div className="rounded-2xl border border-blue-200 bg-blue-50 p-4">
            <div className="flex items-start gap-2 text-blue-600">
                <Lightbulb className="mt-0.5 h-4 w-4 shrink-0" />
                <p className="text-sm">{notice.message}</p>
            </div>
        </div>
    );
}

// ─── phoneme 하이라이트 ───────────────────────────────────────────────────────

/**
 * phonemeResults 배열을 syllableIndex 순으로 정렬한 뒤,
 * 오답(isCorrect=false) 음소는 canonical(strikethrough 빨강) + realized(파랑) 쌍으로,
 * 정답 음소는 canonical만 일반 색으로 렌더한다.
 */
function PhonemeHighlightRow({ phonemeResults }: { phonemeResults: PhonemeResult[] }) {
    const sorted = [...phonemeResults].sort((a, b) => a.syllableIndex - b.syllableIndex);

    return (
        <div className="flex flex-wrap gap-1.5">
            {sorted.map((ph, i) => {
                if (ph.isCorrect) {
                    return (
                        <span key={i} className="font-pretendard rounded px-1.5 py-0.5 text-sm font-medium text-[var(--color-text-primary)]">
                            {ph.canonical}
                        </span>
                    );
                }

                const errorLabel = ph.errorForm ? ERROR_FORM_LABEL[ph.errorForm] : null;
                // posterior is currently absent from the BE PhonemeResult payload — render
                // the low-confidence chip only when the field arrives and is below the
                // gate (matches the 0.55 threshold used by WS1 feedback grading).
                const lowConfidence = typeof ph.posterior === "number" && ph.posterior < 0.55;

                return (
                    <span key={i} className="inline-flex flex-col items-center gap-0.5">
                        <span className="font-pretendard rounded bg-red-50 px-1.5 py-0.5 text-sm font-medium text-red-500 line-through decoration-red-400">
                            {ph.canonical}
                        </span>
                        {ph.realized !== null && (
                            <span className="font-pretendard rounded bg-blue-50 px-1.5 py-0.5 text-sm font-medium text-blue-600 underline underline-offset-2">
                                {ph.realized}
                            </span>
                        )}
                        {ph.realized === null && (
                            <span className="font-pretendard rounded bg-blue-50 px-1.5 py-0.5 text-xs text-blue-400">(생략)</span>
                        )}
                        {errorLabel && (
                            <span className="text-xs text-[var(--color-text-secondary)]">{errorLabel}</span>
                        )}
                        {lowConfidence && (
                            <span className="rounded-full bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-600">확신 낮음</span>
                        )}
                    </span>
                );
            })}
        </div>
    );
}

// ─── 피드백 항목 ──────────────────────────────────────────────────────────────

function FeedbackItem({ feedback, index }: { feedback: PronunciationFeedback; index: number }) {
    const severity = feedbackTypeToSeverity(feedback.type);
    const style = getSeverityStyle(severity);

    const IconComponent =
        style.iconName === "Lightbulb" ? Lightbulb
        : style.iconName === "TriangleAlert" ? TriangleAlert
        : X;

    return (
        <div className={`rounded-xl border p-3 ${style.bgColor} ${style.borderColor}`}>
            <div className={`mb-1 flex items-center gap-1.5 ${style.textColor}`}>
                <IconComponent className="h-3.5 w-3.5 shrink-0" />
                <p className={`font-pretendard text-sm font-bold ${style.textColor}`}>{feedback.type}</p>
            </div>
            <p className="font-pretendard text-sm leading-6 text-[var(--color-text-secondary)]">{feedback.content}</p>
        </div>
    );
}

/**
 * 피드백 목록 렌더러 — severity 우선순위로 정렬 후 ``FEEDBACK_DISPLAY_LIMIT``
 * 만큼만 노출, 초과분은 "더 보기 (+M)" 토글로 펼쳐 볼 수 있다.
 *
 * 정책: vi-cohort 분석에서 utt당 평균 3.86개로 과잉 노출(>=3) 비율이 54%였다.
 * 백엔드 임계값 조정만으로는 컨트롤이 안 돼서 클라이언트 사이드 Top-N cap을
 * 도입했다. 데이터 자체는 그대로 — 렌더링만 줄인다.
 */
function FeedbackList({ feedback }: { feedback: PronunciationFeedback[] }) {
    const [isExpanded, setIsExpanded] = useState(false);

    // severity 정렬은 매 렌더 시 다시 하지 않도록 캐시. 입력 배열이 바뀌면
    // 자연스럽게 재계산.
    const sorted = useMemo(() => sortFeedbackBySeverity(feedback), [feedback]);

    const overflowCount = Math.max(0, sorted.length - FEEDBACK_DISPLAY_LIMIT);
    const visibleItems = isExpanded ? sorted : sorted.slice(0, FEEDBACK_DISPLAY_LIMIT);
    const hasOverflow = overflowCount > 0;

    return (
        <div className="space-y-3">
            {visibleItems.map((feedbackItem, index) => (
                <FeedbackItem key={`${feedbackItem.type}-${index}`} feedback={feedbackItem} index={index} />
            ))}
            {hasOverflow && (
                <button
                    type="button"
                    onClick={() => setIsExpanded((cur) => !cur)}
                    className="inline-flex items-center gap-1 text-sm text-[var(--color-brown-400)] underline underline-offset-2 transition hover:text-[var(--color-brown-500)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] rounded-sm"
                    aria-expanded={isExpanded}
                >
                    {isExpanded ? (
                        <>
                            <ChevronUp className="h-3.5 w-3.5" />
                            접기
                        </>
                    ) : (
                        <>
                            <ChevronDown className="h-3.5 w-3.5" />
                            더 보기 (+{overflowCount})
                        </>
                    )}
                </button>
            )}
        </div>
    );
}

// ─── drill 연습 섹션 ──────────────────────────────────────────────────────────

interface DrillSectionProps {
    drills: DrillPair[];
    onWordClick: (word: string) => void;
}

function DrillSection({ drills, onWordClick }: DrillSectionProps) {
    if (drills.length === 0) return null;

    return (
        <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
            <p className="mb-3 text-sm font-semibold text-[var(--color-text-primary)]">이런 단어도 연습해 보세요</p>
            <div className="space-y-3">
                {drills.map((drill, i) => (
                    <div key={`${drill.canonical}-${drill.realized}-${i}`} className="rounded-xl border border-[var(--color-border)] bg-white p-3">
                        {/* canonical → realized 라벨 */}
                        <p className="mb-2 text-xs font-medium text-[var(--color-text-secondary)]">
                            <span className="text-[var(--color-success)]">{drill.canonical}</span>
                            <span className="mx-1.5 text-[var(--color-text-secondary)]">→</span>
                            <span className="text-[var(--color-error)]">{drill.realized}</span>
                        </p>
                        {/* example words as clickable chips */}
                        <div className="flex flex-wrap gap-1.5">
                            {drill.exampleWords.map((word) => (
                                <button
                                    key={word}
                                    type="button"
                                    onClick={() => onWordClick(word)}
                                    className="rounded-full border border-[var(--color-border)] bg-[var(--color-primary-100)] px-3 py-1 text-xs font-medium text-[var(--color-text-primary)] transition hover:border-[var(--color-primary-400)] hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]"
                                >
                                    {word}
                                </button>
                            ))}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}

// ─── 표준/내 발음 A/B 비교 카드 ───────────────────────────────────────────────

interface AudioCompareCardProps {
    /** Korean text to synthesize for the standard reading. */
    standardText: string;
    /** Object URL of the learner's recording. Null disables the "my voice" button. */
    recordedAudioUrl?: string | null;
}

/**
 * Two-button A/B compare card with a 0.7x slow-mode toggle. Standard reading
 * routes through ``useTTS`` (Gemini TTS, with a speechSynthesis fallback);
 * the learner recording plays via a hidden ``<audio>`` element so we can drive
 * ``playbackRate``. Only one source is audible at a time — starting either
 * stops the other.
 *
 * Slow mode (0.7x) is honored when ``supportsRate`` is true (Gemini ready);
 * on the speechSynthesis fallback it's false and the toggle is disabled.
 */
function AudioCompareCard({ standardText, recordedAudioUrl }: AudioCompareCardProps) {
    const tts = useTTS();
    const [isSlow, setIsSlow] = useState(false);
    const [activeSource, setActiveSource] = useState<"standard" | "recorded" | null>(null);
    const audioRef = useRef<HTMLAudioElement | null>(null);

    const stopAll = () => {
        tts.stop();
        const audio = audioRef.current;
        if (audio) {
            audio.pause();
            try {
                audio.currentTime = 0;
            } catch {
                /* ignore */
            }
        }
        setActiveSource(null);
    };

    // Stop playback when the dialog unmounts or the recording URL changes
    // out from under us (e.g. user navigates).
    useEffect(() => {
        return () => {
            tts.stop();
            const audio = audioRef.current;
            if (audio) audio.pause();
        };
        // We intentionally don't depend on `tts` — its identity changes per render
        // but `stop()` is stable enough for cleanup purposes here.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const rate = isSlow ? 0.7 : 1.0;

    const playStandard = async () => {
        if (!standardText) return;
        stopAll();
        setActiveSource("standard");
        try {
            await tts.speak(standardText, tts.supportsRate ? { rate } : undefined);
        } catch (e) {
            console.warn("[audio-compare] standard playback failed:", e);
        } finally {
            // Once speak() resolves we're done playing.
            setActiveSource((cur) => (cur === "standard" ? null : cur));
        }
    };

    const playRecorded = async () => {
        const audio = audioRef.current;
        if (!audio || !recordedAudioUrl) return;
        stopAll();
        try {
            audio.playbackRate = rate;
            audio.currentTime = 0;
            await audio.play();
            setActiveSource("recorded");
        } catch (e) {
            console.warn("[audio-compare] recorded playback failed:", e);
            setActiveSource(null);
        }
    };

    const handleRecordedEnded = () => {
        setActiveSource((cur) => (cur === "recorded" ? null : cur));
    };

    const slowDisabled = !tts.supportsRate && !recordedAudioUrl;

    return (
        <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
            <div className="mb-3 flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-[var(--color-text-primary)]">소리 비교</p>
                {/* 슬로우 모드 토글 */}
                <button
                    type="button"
                    onClick={() => setIsSlow((s) => !s)}
                    disabled={slowDisabled}
                    aria-pressed={isSlow}
                    aria-label="슬로우 재생 모드 토글"
                    title={slowDisabled ? "느린 재생을 사용할 수 없어요" : isSlow ? "현재 0.7배속" : "현재 1.0배속"}
                    className={cn(
                        "rounded-full border px-3 py-1 text-xs font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] disabled:cursor-not-allowed disabled:opacity-50",
                        isSlow
                            ? "border-[var(--color-brown-300)] bg-[var(--color-brown-100)] text-[var(--color-brown-500)]"
                            : "border-[var(--color-border)] bg-white text-[var(--color-text-secondary)] hover:bg-[var(--color-primary-100)]",
                    )}
                >
                    {isSlow ? "0.7×" : "1.0×"}
                </button>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {/* 표준 재생 */}
                <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                        if (activeSource === "standard") {
                            stopAll();
                        } else {
                            void playStandard();
                        }
                    }}
                    disabled={!standardText}
                    className={cn(
                        "h-10 justify-center border-[var(--color-border)]",
                        activeSource === "standard" && "border-[var(--color-success)] bg-[var(--color-success)]/10 text-[var(--color-success)]",
                    )}
                >
                    {activeSource === "standard" ? <Square className="mr-1.5 h-3.5 w-3.5" /> : <Volume2 className="mr-1.5 h-3.5 w-3.5" />}
                    {activeSource === "standard" ? "정지" : "표준 재생"}
                </Button>

                {/* 내 발음 재생 */}
                <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                        if (activeSource === "recorded") {
                            stopAll();
                        } else {
                            void playRecorded();
                        }
                    }}
                    disabled={!recordedAudioUrl}
                    className={cn(
                        "h-10 justify-center border-[var(--color-border)]",
                        activeSource === "recorded" && "border-[var(--color-primary-400)] bg-[var(--color-primary-100)] text-[var(--color-primary-500)]",
                    )}
                >
                    {activeSource === "recorded" ? <Square className="mr-1.5 h-3.5 w-3.5" /> : <Mic className="mr-1.5 h-3.5 w-3.5" />}
                    {activeSource === "recorded" ? "정지" : recordedAudioUrl ? "내 발음 재생" : "녹음 없음"}
                </Button>
            </div>

            <audio
                ref={audioRef}
                src={recordedAudioUrl ?? undefined}
                onEnded={handleRecordedEnded}
                onPause={handleRecordedEnded}
                preload="metadata"
                className="hidden"
            />
        </div>
    );
}

// ─── 메인 Dialog ──────────────────────────────────────────────────────────────

/** 알려진 notice.type 집합 */
const KNOWN_NOTICE_TYPES = new Set(["reading_performance", "audio_off_script"]);

export function PronunciationResultDetailDialog({ item, open, onOpenChange, onRetry, drills, recordedAudioUrl, previousUserPronunciation, attemptCount }: PronunciationResultDetailDialogProps) {
    const [isSaving, setIsSaving] = useState(false);
    const [placementWeakSigs, setPlacementWeakSigs] = useState<PlacementWeakSignature[] | null>(null);
    const router = useRouter();

    // 학습자 L1 — 동기 캐시 스냅샷 사용. 캐시 미스 시 null(폴백 = 전체 노출).
    const learnerL1 = useMemo(() => {
        const cached = peekCachedProfile();
        return cached ? mapNationalCodeToL1(cached.nationalCode) : null;
    }, []);

    // placement 약점 조회 — drill 정렬에 활용. 실패 시 null로 폴백.
    useEffect(() => {
        if (!open) return;
        let cancelled = false;
        getPlacementStatus().then((status) => {
            if (cancelled) return;
            if (status.placementCompleted && status.weakSignatures && status.weakSignatures.length > 0) {
                setPlacementWeakSigs(status.weakSignatures);
            }
        }).catch(() => { /* 무시 — drill 정렬만 영향 */ });
        return () => { cancelled = true; };
    }, [open]);

    // placement 약점 기준으로 drill 정렬 — 관련도 높은 순
    const activeDrills = useMemo(() => {
        const raw = drills?.filter((d) => d.exampleWords.length > 0) ?? [];
        if (!placementWeakSigs || placementWeakSigs.length === 0) return raw;
        return [...raw].sort((a, b) => {
            const sa = drillRelevanceScore(a, placementWeakSigs);
            const sb = drillRelevanceScore(b, placementWeakSigs);
            return sb - sa;
        });
    }, [drills, placementWeakSigs]);

    const handleDrillWordClick = (word: string) => {
        // 1음절 단어는 phoneme 수가 적어 utterance_guard(< 3 phonemes)에 폐기될
        // 가능성이 높음. 라우팅 차단 + 더 긴 문장 안내로 빈 결과를 피한다.
        if (word.trim().length <= 1) {
            showWarningToast(
                "한 글자 단어는 정확한 분석이 어려워요.",
                "추천 문장으로 더 긴 발화를 연습해 보세요.",
            );
            return;
        }
        onOpenChange(false);
        router.push(`/speech?q=${encodeURIComponent(word)}`);
    };

    // 새 응답 필드 누락 / 미지 타입 추적 (WS3·WS4 호환 감시)
    useEffect(() => {
        if (!item || !open) return;

        const jobId = undefined; // dialog는 jobId 미보유 — 상위에서 prop으로 받을 경우 여기 추가

        if (!item.phonemeResults) {
            reportWarning("expected field missing", {
                context: "result-dialog",
                field: "phonemeResults",
                ...(jobId ? { jobId } : {}),
            });
        }

        if (!item.recognizedText) {
            reportWarning("expected field missing", {
                context: "result-dialog",
                field: "recognizedText",
                ...(jobId ? { jobId } : {}),
            });
        }

        if (item.notice && !KNOWN_NOTICE_TYPES.has(item.notice.type)) {
            reportWarning("unknown notice.type received", {
                context: "result-dialog",
                field: "notice.type",
                noticeType: item.notice.type,
                ...(jobId ? { jobId } : {}),
            });
        }
    }, [item, open]);

    const handleSave = async () => {
        if (!item || isSaving) return;

        try {
            setIsSaving(true);
            await saveSpeechBookmark(toBookmarkPayload(item));
            showSuccessToast("오답노트에 저장했어요.");
            onOpenChange(false);
        } catch (error) {
            // Track-P — auth-required 는 글로벌 listener 가 dialog + toast 처리.
            if (isAuthRequiredError(error)) {
                return;
            }
            showErrorToast(getErrorMessage(error));
        } finally {
            setIsSaving(false);
        }
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="border-[var(--color-border)] bg-[var(--color-surface)] sm:max-w-xl">
                <DialogHeader>
                    <DialogTitle className="text-xl text-[var(--color-text-primary)]">발음 상세 결과</DialogTitle>
                    <DialogDescription>내 발음과 표준 발음을 비교하고 피드백을 확인해 보세요.</DialogDescription>
                </DialogHeader>

                {item && (
                    <div className="space-y-5">
                        {/* notice 유형별 UI 분기 — 가장 먼저 표시 */}
                        {item.notice && (
                            <NoticeBlock
                                notice={item.notice}
                                onRetry={onRetry ? () => { onRetry(); onOpenChange(false); } : undefined}
                            />
                        )}

                        {/* P2.11 — 다시 풀기 모드 비교 뷰 */}
                        {previousUserPronunciation && (
                            <div className="rounded-2xl border border-[var(--color-primary-300)] bg-[var(--color-primary-100)] p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-brown-400)]">
                                    {attemptCount && attemptCount > 1 ? `${attemptCount}번째 시도` : "다시 풀기"} · 이전과 비교
                                </p>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                                    <div className="rounded-xl bg-white/70 px-3 py-2">
                                        <p className="text-[10px] uppercase tracking-wider text-[var(--color-text-secondary)]">이전 시도</p>
                                        <p className="font-pretendard text-lg font-semibold text-[var(--color-text-secondary)]">
                                            {previousUserPronunciation}
                                        </p>
                                    </div>
                                    <div className="rounded-xl bg-white px-3 py-2">
                                        <p className="text-[10px] uppercase tracking-wider text-[var(--color-brown-400)]">이번 시도</p>
                                        <p className={`font-pretendard text-lg font-semibold ${item.isCorrect ? "text-[var(--color-success)]" : "text-[var(--color-error)]"}`}>
                                            {item.recognizedText || item.userPronunciation || "(분석 결과 없음)"}
                                        </p>
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* 원문 */}
                        {item.original && (
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">원문</p>
                                <p className="font-pretendard text-2xl font-semibold text-[var(--color-text-primary)]">{item.original}</p>
                            </div>
                        )}

                        {/* 표준발음 / 내가 말한 것 3행 구조 */}
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                            {/* 표준 발음 */}
                            <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">표준 발음</p>
                                <p className="font-pretendard text-2xl font-bold text-[var(--color-success)]">{item.standardPronunciation}</p>
                            </div>

                            {/* 내가 말한 것 (recognizedText 우선, 없으면 userPronunciation 폴백) */}
                            <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4">
                                <p className="mb-2 text-xs font-semibold text-[var(--color-text-secondary)]">내가 말한 것</p>
                                {item.recognizedText ? (
                                    <p className={`font-pretendard text-2xl font-bold ${item.isCorrect ? "text-[var(--color-text-primary)]" : "text-[var(--color-error)]"}`}>
                                        {item.recognizedText}
                                    </p>
                                ) : item.userPronunciation ? (
                                    <p className={`font-pretendard text-2xl font-bold ${item.isCorrect ? "text-[var(--color-text-primary)]" : "text-[var(--color-error)]"}`}>
                                        {item.userPronunciation}
                                    </p>
                                ) : (
                                    <p className="font-pretendard text-lg text-[var(--color-text-secondary)] opacity-60">(녹음을 분석할 수 없어요)</p>
                                )}
                            </div>
                        </div>

                        {/* 표준 / 내 발음 A/B 재생 + 슬로우 토글 — 원문(raw 한글) 또는 녹음 중
                            하나라도 있을 때만 노출. `standardPronunciation` 은 g2pk2 가 변환한
                            발음 표기(예: "조아하는 음시기") 이므로 TTS 에 절대로 넘기지 않는다 —
                            합성 결과가 어색한 발음으로 굳어진다. 원문이 없으면 standardText="" 라
                            "표준 재생" 버튼은 자동 disabled (line 455). */}
                        {(item.original || recordedAudioUrl) && (
                            <AudioCompareCard
                                standardText={item.original ?? ""}
                                recordedAudioUrl={recordedAudioUrl}
                            />
                        )}

                        {/* phoneme-level 자모 하이라이트 */}
                        {item.phonemeResults && item.phonemeResults.length > 0 && (
                            <div className="rounded-2xl border border-[var(--color-border)] p-4">
                                <p className="mb-3 text-xs font-semibold text-[var(--color-text-secondary)]">음소 단위 비교</p>
                                <p className="mb-2 text-xs text-[var(--color-text-secondary)]">
                                    <span className="mr-3 text-red-500 line-through">목표 자모</span>
                                    <span className="text-blue-500 underline underline-offset-2">실현 자모</span>
                                </p>
                                <PhonemeHighlightRow phonemeResults={item.phonemeResults} />
                            </div>
                        )}

                        {/* 피드백 */}
                        <div className="rounded-2xl border border-[var(--color-border)] p-4">
                            <div className="mb-3 flex items-center justify-between gap-3">
                                <p className="text-sm font-semibold text-[var(--color-text-primary)]">피드백</p>
                                {/* "연습 필요" 배지: 오답이면서 실제 피드백 내용이 있을 때만 표시 */}
                                {!item.isCorrect && item.feedback.length > 0 && (
                                    <span className="rounded-full bg-[var(--color-error)] px-3 py-1 text-xs font-semibold text-white">연습 필요</span>
                                )}
                            </div>

                            {item.feedback.length > 0 ? (
                                <FeedbackList feedback={item.feedback} />
                            ) : item.isCorrect ? (
                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm font-medium text-[var(--color-success)]">
                                    정확하게 발음했어요!
                                </p>
                            ) : (
                                <p className="rounded-xl bg-[var(--color-primary-100)] p-3 text-sm text-[var(--color-text-secondary)]">
                                    추가 분석이 필요한 발화입니다. 또렷하게 다시 한 번 녹음해 보세요.
                                </p>
                            )}
                        </div>

                        {/* P3.14 — articulation 가이드 (텍스트 MVP). phoneme 진단의 l1Signature에
                            매칭되는 카드만 노출되며, 매칭이 없으면 카드 컴포넌트 내부에서 null 반환.
                            learnerL1 필터: 학습자 L1과 일치하는 prefix 시그니처만 노출. */}
                        {item.phonemeResults && item.phonemeResults.length > 0 && (
                            <ArticulationGuideCard
                                signatures={item.phonemeResults.map((ph) => ph.l1Signature)}
                                learnerL1={learnerL1}
                            />
                        )}

                        {/* 일반 오답 OR 빈 피드백(분석 불확실) — 다시 녹음 CTA
                            isCorrect=true 인 경우(정답)에는 재시도 CTA 불필요.
                            (notice 가 있으면 NoticeBlock 의 CTA 가 처리하므로 중복 방지) */}
                        {!item.isCorrect && !item.notice && onRetry && (
                            <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => {
                                    onRetry();
                                    onOpenChange(false);
                                }}
                                className="w-full border-[var(--color-border)] bg-white text-[var(--color-brown-400)] hover:bg-[var(--color-primary-100)]"
                            >
                                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                                이 문장 다시 녹음하기
                            </Button>
                        )}

                        {/* 연습 단어 추천 (drills) */}
                        {activeDrills.length > 0 && (
                            <DrillSection drills={activeDrills} onWordClick={handleDrillWordClick} />
                        )}

                        {/* 오답노트 저장 버튼 */}
                        <div>
                            <Button
                                type="button"
                                onClick={handleSave}
                                disabled={isSaving}
                                className="h-13 w-full rounded-2xl !bg-[#e8c552] px-6 text-lg !text-[#5b3a29] hover:!bg-[#dfbb46] disabled:cursor-not-allowed disabled:opacity-70"
                            >
                                {isSaving ? "저장 중..." : "내 오답노트에 저장하기"}
                            </Button>
                        </div>
                    </div>
                )}
            </DialogContent>
        </Dialog>
    );
}

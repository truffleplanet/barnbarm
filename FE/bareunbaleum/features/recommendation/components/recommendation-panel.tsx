"use client";

import { useEffect, useMemo, useState } from "react";
import { Sparkles, ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import type {
    LearnerL1,
    RecommendedSentence,
    RecommendedTag,
} from "@/features/recommendation/data/sentences";
import { rankSentencesForLearner } from "@/features/recommendation/utils/recommend";
import type { PlacementWeakSignature } from "@/features/placement/types/placement";
import { cn } from "@/lib/utils";

const INITIAL_VISIBLE = 6;
const PAGE_SIZE = 6;

interface RecommendationPanelProps {
    /**
     * 로그인된 사용자의 L1 토큰. ``mapNationalCodeToL1``의 출력을 그대로 넘긴다.
     * ``null``이면 비로그인 또는 매핑 불가 → 일반 추천만 노출.
     */
    userL1?: LearnerL1 | null;
    /**
     * 문장 카드를 클릭했을 때 호출된다. ``SpeechPageClient``의 ``handleSearch``로
     * 그대로 흘려보내면 기존 검색 흐름과 동일하게 분석으로 진행된다.
     */
    onSelect: (sentence: string) => void;
    /** 외부 컨테이너 추가 클래스. 진입 화면 페이지에서 너비 / 마진 조절용. */
    className?: string;
    /**
     * P2.9 — 마이페이지에서 사용자의 약점 음운 변화에 매칭되는 문장만 필터링할 때
     * 사용. 예: 사용자가 받침 ㄹ을 자주 틀리면 ``"coda-l"`` 을 넘긴다.
     * ``null`` / ``undefined`` 이면 필터 없이 전체 라이브러리를 노출한다 (기본 동작).
     *
     * 매칭 문장이 0개일 때는 fallback으로 전체 추천을 노출하며 상단 안내 문구를 바꾼다.
     */
    tagFilter?: RecommendedTag | null;
    /**
     * P3.15 — placement 약점 시그니처. 지정 시 L1 가중치와 합산하여
     * 약점 자극 문장이 상위에 노출된다. ``null``이면 L1 baseline만 사용.
     */
    placementWeakSignatures?: PlacementWeakSignature[] | null;
    /** 패널 타이틀 (기본: "이런 문장은 어떠세요?"). 약점 기반 카드에서는 다른 문구로 교체. */
    title?: string;
    /** 패널 부제. 지정 시 학습자 L1에 따른 기본 문구 대신 사용한다. */
    subtitleOverride?: string;
}

interface ChipMeta {
    label: string;
    className: string;
}

/**
 * 카드에 노출되는 칩 메타데이터. ``coda-l``과 ``vi-challenge``를 동시에 보유한
 * 카드는 ``vi-challenge`` 만 표시하여 시각 노이즈를 줄인다.
 *
 * 색상 토큰은 ``globals.css``의 ``--color-*``와 ``drill`` UI 톤을 따른다.
 */
function getDisplayTagChips(tags: readonly RecommendedTag[]): ChipMeta[] {
    const chips: ChipMeta[] = [];

    if (tags.includes("vi-challenge")) {
        chips.push({
            label: "VI 도전",
            className: "border-[var(--color-error)]/40 bg-[var(--color-error)]/10 text-[var(--color-error)]",
        });
    } else if (tags.includes("coda-l")) {
        chips.push({
            label: "받침 ㄹ",
            className: "border-[var(--color-brown-300)]/50 bg-[var(--color-brown-100)] text-[var(--color-brown-500)]",
        });
    }

    if (tags.includes("carrier-phrase")) {
        chips.push({
            label: "대화",
            className: "border-[var(--color-primary-300)] bg-[var(--color-primary-100)] text-[var(--color-brown-400)]",
        });
    } else if (tags.includes("common")) {
        chips.push({
            label: "추천",
            className: "border-[var(--color-primary-300)] bg-[var(--color-primary-100)] text-[var(--color-brown-400)]",
        });
    }

    return chips;
}

function getDifficultyChipClass(difficulty: RecommendedSentence["difficulty"]): string {
    switch (difficulty) {
        case "Beginner":
            return "border-[var(--color-success)]/30 bg-[var(--color-success)]/10 text-[var(--color-success)]";
        case "Intermediate":
            return "border-[var(--color-primary-500)]/40 bg-[var(--color-primary-200)] text-[var(--color-brown-500)]";
        case "Advance":
            return "border-[var(--color-brown-400)]/40 bg-[var(--color-brown-100)] text-[var(--color-brown-500)]";
        case "Fluent":
            return "border-[var(--color-brown-500)]/50 bg-[var(--color-brown-200)] text-[var(--color-brown-500)]";
    }
}

function getDifficultyLabel(difficulty: RecommendedSentence["difficulty"]): string {
    // KR 라벨로 노출. doc §1 매트릭스 행 라벨을 한국어로 옮긴 것.
    switch (difficulty) {
        case "Beginner":
            return "초급";
        case "Intermediate":
            return "중급";
        case "Advance":
            return "고급";
        case "Fluent":
            return "유창";
    }
}

/**
 * 진입 화면에 노출되는 추천 문장 패널.
 *
 * 데이터는 정적 번들(``RECOMMENDED_SENTENCES``)을 ``rankSentencesForLearner``로
 * 학습자 L1에 맞춰 재정렬하며, 초기 6개 + 더보기 6개씩 점진 노출한다.
 * 카드 클릭은 ``onSelect`` 로 텍스트만 전달 — 라우팅/검색 책임은 부모가 가진다.
 */
export function RecommendationPanel({
    userL1 = null,
    onSelect,
    className,
    tagFilter = null,
    title,
    subtitleOverride,
    placementWeakSignatures = null,
}: RecommendationPanelProps) {
    const ranked = useMemo(
        () => rankSentencesForLearner(userL1 ?? null, placementWeakSignatures ?? null),
        [userL1, placementWeakSignatures],
    );

    // tagFilter 가 지정되면 매칭 문장만 우선 노출. 매칭이 0건이면 전체 추천으로 fallback
    // 하여 카드를 빈 채로 두지 않는다 (사용자 입장에서는 "추천 자체"가 사라지는 게 더 혼란).
    const { sentences: filtered, isFiltered } = useMemo(() => {
        if (!tagFilter) return { sentences: ranked, isFiltered: false };
        const matched = ranked.filter((sentence) => sentence.tags.includes(tagFilter));
        if (matched.length === 0) return { sentences: ranked, isFiltered: false };
        return { sentences: matched, isFiltered: true };
    }, [ranked, tagFilter]);

    const [visibleCount, setVisibleCount] = useState(INITIAL_VISIBLE);

    // tagFilter 가 바뀌면 더보기 누적 카운트를 초기화한다 (예: 추천 카드 재계산).
    useEffect(() => {
        setVisibleCount(INITIAL_VISIBLE);
    }, [tagFilter]);

    const visible = filtered.slice(0, visibleCount);
    const canShowMore = visibleCount < filtered.length;

    const baseSubtitle =
        userL1 === "VI"
            ? "베트남 학습자가 자주 어려워하는 받침 ㄹ을 포함한 문장부터 보여드려요."
            : userL1 === "ZH" || userL1 === "JA"
                ? "많은 학습자에게 검증된 표준 문장을 모았어요."
                : "어떤 문장으로 시작할지 고민될 때, 화자들에게 가장 많이 녹음된 문장부터 보여드려요.";

    const hasPlacementWeakness = placementWeakSignatures && placementWeakSignatures.length > 0;

    const subtitle = subtitleOverride
        ?? (isFiltered
            ? "최근 자주 틀리는 발음에 맞춘 문장을 골랐어요."
            : hasPlacementWeakness
                ? "진단에서 발견된 약점을 자극하는 문장을 우선으로 보여드려요."
                : baseSubtitle);

    return (
        <section
            className={cn(
                "w-full rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_12px_28px_rgba(91,58,41,0.06)] sm:p-6",
                className,
            )}
            aria-labelledby="recommendation-panel-title"
        >
            <header className="mb-4 flex items-start gap-3">
                <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
                    <Sparkles className="h-4 w-4" />
                </span>
                <div className="flex-1">
                    <h2
                        id="recommendation-panel-title"
                        className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg"
                    >
                        {title ?? "이런 문장은 어떠세요?"}
                    </h2>
                    <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">
                        {subtitle}
                    </p>
                </div>
            </header>

            <ul className="flex flex-col gap-2.5" role="list">
                {visible.map((sentence) => {
                    const chips = getDisplayTagChips(sentence.tags);
                    return (
                        <li key={sentence.text}>
                            <button
                                type="button"
                                onClick={() => onSelect(sentence.text)}
                                className={cn(
                                    "group flex w-full items-center gap-3 rounded-2xl border border-[var(--color-border)] bg-white px-4 py-3 text-left transition",
                                    "hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-100)]",
                                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]",
                                )}
                                aria-label={`추천 문장 연습 시작: ${sentence.text}`}
                            >
                                <div className="flex flex-1 flex-col gap-1.5">
                                    <p className="font-pretendard text-sm font-semibold leading-6 text-[var(--color-text-primary)] sm:text-base">
                                        {sentence.text}
                                    </p>
                                    <div className="flex flex-wrap items-center gap-1.5">
                                        <span
                                            className={cn(
                                                "inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium",
                                                getDifficultyChipClass(sentence.difficulty),
                                            )}
                                        >
                                            {getDifficultyLabel(sentence.difficulty)}
                                        </span>
                                        {chips.map((chip) => (
                                            <span
                                                key={chip.label}
                                                className={cn(
                                                    "inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium",
                                                    chip.className,
                                                )}
                                            >
                                                {chip.label}
                                            </span>
                                        ))}
                                    </div>
                                </div>
                                <ArrowRight
                                    className="h-4 w-4 shrink-0 text-[var(--color-text-secondary)] transition group-hover:translate-x-0.5 group-hover:text-[var(--color-brown-500)]"
                                    aria-hidden="true"
                                />
                            </button>
                        </li>
                    );
                })}
            </ul>

            {canShowMore && (
                <div className="mt-4 flex justify-center">
                    <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() =>
                            setVisibleCount((current) => Math.min(current + PAGE_SIZE, filtered.length))
                        }
                        className="border-[var(--color-border)] bg-white text-[var(--color-brown-400)] hover:bg-[var(--color-primary-100)]"
                    >
                        더 보기
                    </Button>
                </div>
            )}
        </section>
    );
}

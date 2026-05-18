"use client";

/**
 * P3.14 — Articulation 가이드 카드 (텍스트 MVP).
 *
 * 결과 dialog에서 phoneme 진단(``l1Signature``)으로 매칭된 motor instructions를
 * 학습자에게 한국어 평문으로 노출한다. 이미지/SVG asset이 없으므로 lucide
 * 아이콘 + 텍스트만 사용한다.
 *
 * Render policy:
 * - 매칭 가이드가 0개면 ``null`` 반환 — 호출자는 조건부 렌더링을 따로 안 해도 된다.
 * - 1~3개까지 카드 형태로 노출 (``selectArticulationGuides`` 기본 ``maxCount``).
 * - 첫 카드는 펼친 상태(``defaultOpen``)로 시작 — 학습자가 즉시 도움말을 볼 수 있게.
 *
 * P3.14.1 변경:
 * - ``learnerL1`` prop 추가 — 학습자 L1에 맞는 시그니처만 필터링.
 * - practiceCue TTS 재생 버튼 추가 — 연습 큐 옆 Volume2 아이콘 클릭 시 TTS 발화.
 */

import { useMemo, useState } from "react";
import { ChevronDown, ChevronUp, Megaphone, Sparkles, Volume2 } from "lucide-react";

import { ArticulationGuide, selectArticulationGuides } from "@/features/articulation/data/phoneme-guides";
import { useTTS } from "@/lib/tts/provider";
import { cn } from "@/lib/utils";

interface ArticulationGuideCardProps {
    /**
     * 진단된 phoneme의 ``l1Signature`` 값 배열.
     * ``null``/``undefined`` 항목은 자동으로 걸러진다.
     */
    signatures: ReadonlyArray<string | null | undefined>;
    /**
     * 학습자 모국어(L1) 코드. 지정하면 해당 L1 prefix(ZH_, JA_, VI_ 시작)를 가진
     * 시그니처만 노출한다. ``null``/``undefined``이면 전체 시그니처를 그대로 노출(폴백).
     */
    learnerL1?: "ZH" | "JA" | "VI" | null;
    /** 노출 상한. 기본 3개. */
    maxCount?: number;
    /** ``cn()``으로 전달할 추가 className — 부모 레이아웃에서 spacing 등 조정용. */
    className?: string;
}

/**
 * practiceCue 문자열에서 TTS 발화용 텍스트를 추출한다.
 *
 * 전략:
 * 1. 작은따옴표 또는 큰따옴표 안에 있는 첫 번째 텍스트를 추출한다.
 * 2. 매칭 없으면 원본 cue 전체를 반환한다.
 *
 * 예: "'라라라'를 빠르게 반복..." 에서 "라라라"를 추출.
 */
export function extractPracticeCueText(cue: string): string {
    // 작은따옴표(‘’ 포함) 또는 큰따옴표 안의 첫 텍스트를 추출.
    const match = cue.match(/[‘’'"'"']([^‘’'"'"']+)[‘’'"'"']/u);
    return match ? (match[1] ?? cue) : cue;
}

/** 우선순위 chip 라벨 한국어 매핑. */
const PRIORITY_LABEL: Record<ArticulationGuide["priority"], string> = {
    core: "핵심",
    common: "자주",
    edge: "참고",
};

/**
 * 한 가이드 항목 — 접힘/펼침 토글 지원.
 *
 * 펼친 상태에서는 5개 필드(입 모양 / 혀 위치 / 핵심 팁 / 흔한 실수 / 연습 큐)를
 * 모두 보여주고, 접힌 상태에서는 ``keyTip``만 한 줄 미리보기로 보여준다.
 *
 * 연습 큐(practiceCue)에는 TTS 재생 버튼을 함께 노출한다. 클릭 시 따옴표 안
 * 단어/문장을 추출해 TTS로 발화한다.
 */
function GuideAccordion({ guide, defaultOpen }: { guide: ArticulationGuide; defaultOpen: boolean }) {
    const [isOpen, setIsOpen] = useState(defaultOpen);
    const tts = useTTS();

    const handlePracticeCueTTS = () => {
        const text = extractPracticeCueText(guide.practiceCue);
        void tts.speak(text);
    };

    return (
        <div className="rounded-2xl border border-[var(--color-border)] bg-white p-4">
            <button
                type="button"
                onClick={() => setIsOpen((cur) => !cur)}
                aria-expanded={isOpen}
                className="flex w-full items-start justify-between gap-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] focus-visible:ring-offset-1 rounded-md"
            >
                <div className="flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                        <p className="font-pretendard text-sm font-bold text-[var(--color-text-primary)]">{guide.title}</p>
                        <span
                            className={cn(
                                "rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
                                guide.priority === "core" && "bg-[var(--color-primary-300)] text-[var(--color-brown-500)]",
                                guide.priority === "common" && "bg-[var(--color-primary-100)] text-[var(--color-brown-400)]",
                                guide.priority === "edge" && "bg-[var(--color-brown-100)] text-[var(--color-brown-400)]",
                            )}
                        >
                            {PRIORITY_LABEL[guide.priority]}
                        </span>
                    </div>
                    {!isOpen && (
                        <p className="font-pretendard text-xs leading-5 text-[var(--color-text-secondary)]">{guide.keyTip}</p>
                    )}
                </div>
                {isOpen ? (
                    <ChevronUp className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-text-secondary)]" />
                ) : (
                    <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-text-secondary)]" />
                )}
            </button>

            {isOpen && (
                <dl className="mt-3 space-y-2.5 border-t border-[var(--color-border)] pt-3">
                    <GuideField label="입 모양" value={guide.mouthShape} />
                    <GuideField label="혀 위치" value={guide.tonguePosition} />
                    <GuideField label="핵심 팁" value={guide.keyTip} accent />
                    <GuideField label="흔한 실수" value={guide.commonMistake} />
                    <GuideField
                        label="연습 큐"
                        value={guide.practiceCue}
                        accent
                        onTTS={handlePracticeCueTTS}
                        ttsLabel={extractPracticeCueText(guide.practiceCue)}
                    />
                </dl>
            )}
        </div>
    );
}

/**
 * 한 필드(label + value) 한 줄.
 *
 * ``accent``는 핵심 팁/연습 큐처럼 시각적으로 강조하고 싶은 필드용. 배경을
 * 따뜻한 톤으로 깔고 텍스트를 brown으로 끌어올린다.
 *
 * ``onTTS``가 있으면 dt 오른쪽에 Volume2 재생 버튼을 노출한다 (연습 큐 전용).
 */
function GuideField({
    label,
    value,
    accent = false,
    onTTS,
    ttsLabel,
}: {
    label: string;
    value: string;
    accent?: boolean;
    /** TTS 재생 콜백. 있으면 필드 헤더 옆에 재생 버튼을 렌더한다. */
    onTTS?: () => void;
    /** 재생 버튼의 aria-label에 사용할 텍스트 (보통 따옴표 안 단어). */
    ttsLabel?: string;
}) {
    return (
        <div
            className={cn(
                "rounded-lg px-3 py-2",
                accent ? "bg-[var(--color-primary-100)]" : "bg-transparent",
            )}
        >
            <div className="flex items-center justify-between gap-2">
                <dt className="font-pretendard text-[11px] font-semibold uppercase tracking-wider text-[var(--color-text-secondary)]">{label}</dt>
                {onTTS && (
                    <button
                        type="button"
                        onClick={(e) => {
                            e.stopPropagation();
                            onTTS();
                        }}
                        aria-label={ttsLabel ? `"${ttsLabel}" 듣기` : "연습 큐 듣기"}
                        title={ttsLabel ? `"${ttsLabel}" 듣기` : "연습 큐 듣기"}
                        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[var(--color-brown-400)] transition hover:bg-[var(--color-brown-100)] hover:text-[var(--color-brown-500)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)]"
                    >
                        <Volume2 className="h-3.5 w-3.5" />
                    </button>
                )}
            </div>
            <dd className="font-pretendard mt-0.5 text-sm leading-6 text-[var(--color-text-primary)]">{value}</dd>
        </div>
    );
}

/**
 * 결과 dialog용 articulation 가이드 섹션.
 *
 * 매칭 가이드가 없으면 ``null``을 반환하므로 호출자는 별도 ``hasGuides`` 체크
 * 없이 그냥 렌더해도 안전하다.
 *
 * ``learnerL1``이 있으면 해당 L1 prefix로 시작하는 시그니처만 필터링한 뒤
 * ``selectArticulationGuides``로 전달한다. 없으면 전체 시그니처를 그대로 사용한다.
 */
export function ArticulationGuideCard({ signatures, learnerL1, maxCount = 3, className }: ArticulationGuideCardProps) {
    // L1 필터링: learnerL1 있으면 해당 prefix만, 없으면 전체.
    const filteredSignatures = useMemo(() => {
        if (!learnerL1) return signatures;
        const prefix = `${learnerL1}_`;
        return signatures.filter((sig) => typeof sig === "string" && sig.startsWith(prefix));
    }, [signatures, learnerL1]);

    // 매칭 결과는 ``filteredSignatures`` 입력이 바뀔 때만 재계산. dialog가 다시 그릴 때
    // 동일 배열이면 동일 결과가 유지된다.
    const guides = useMemo(() => selectArticulationGuides(filteredSignatures, maxCount), [filteredSignatures, maxCount]);

    if (guides.length === 0) return null;

    return (
        <section
            className={cn(
                "rounded-2xl border border-[var(--color-primary-300)] bg-[var(--color-primary-100)]/60 p-4",
                className,
            )}
            aria-label="발음 자세 안내"
        >
            <header className="mb-3 flex items-center gap-2">
                <Megaphone className="h-4 w-4 shrink-0 text-[var(--color-brown-500)]" />
                <h3 className="font-pretendard text-sm font-bold text-[var(--color-text-primary)]">
                    이렇게 발음해 보세요
                </h3>
                <span className="ml-auto inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-[var(--color-brown-400)]">
                    <Sparkles className="h-3 w-3" />
                    {guides.length}개 가이드
                </span>
            </header>

            <p className="mb-3 font-pretendard text-xs leading-5 text-[var(--color-text-secondary)]">
                내 모국어 학습자가 자주 어려워하는 발음을 입 모양·혀 위치·호흡 단계로 설명해요.
            </p>

            <div className="space-y-2.5">
                {guides.map((guide, idx) => (
                    <GuideAccordion key={guide.signature} guide={guide} defaultOpen={idx === 0} />
                ))}
            </div>
        </section>
    );
}

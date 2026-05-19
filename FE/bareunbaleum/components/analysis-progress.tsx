"use client";

/**
 * AnalysisProgress — 발음 분석 파이프라인 진행 상황 시각화 컴포넌트.
 *
 * 채택 방식: 추정 progress bar + 단계 라벨 (3단계 사이클)
 *
 * - 전체 분석 예상 소요 시간을 TOTAL_DURATION_MS 로 설정한다.
 * - 0.5초마다 progress 를 자동 증가시켜 추정 완료율을 표시한다.
 * - 최대 95% 까지만 자동 증가 — 실제 완료 시 100% 로 스냅.
 * - 단계 라벨은 elapsed time 기반으로 3단계를 자동 사이클한다:
 *     1단계 (0~30%): "음소 인식 중" — ASR 단계 대응
 *     2단계 (30~70%): "발음 분석 중" — GOP/스코어링 대응
 *     3단계 (70~95%): "피드백 생성 중" — 메시지 생성 대응
 * - 95% 이상 & 미완료: "조금만 더 기다려 주세요" 메시지로 전환
 * - `isComplete=true` 시 progress 100% 와 완료 메시지 표시
 *
 * @param isActive      - 분석이 진행 중인지 여부 (false 이면 컴포넌트 숨김)
 * @param isComplete    - 분석 완료 여부 (true 이면 100% 및 완료 메시지)
 * @param statusText    - 부모가 넘기는 실시간 상태 텍스트 (없으면 단계 라벨 사용)
 * @param className     - 추가 CSS 클래스
 */

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/** 예상 분석 소요 시간 (ms). 실제 BE 응답이 더 빠르거나 느릴 수 있다. */
const TOTAL_DURATION_MS = 7_000;
/** progress 업데이트 간격 (ms) */
const TICK_MS = 500;
/** 자동 progress 최대값 (%) — 실제 완료 전 100에 도달하지 않게 */
const MAX_AUTO_PERCENT = 95;

interface AnalysisStage {
    threshold: number; // percent 기준
    label: string;
}

const STAGES: AnalysisStage[] = [
    { threshold: 0, label: "음소 인식 중" },
    { threshold: 30, label: "발음 분석 중" },
    { threshold: 70, label: "피드백 생성 중" },
];

const DELAY_LABEL = "조금만 더 기다려 주세요";
const COMPLETE_LABEL = "분석이 완료되었어요";

interface AnalysisProgressProps {
    isActive: boolean;
    isComplete?: boolean;
    statusText?: string;
    className?: string;
}

export function AnalysisProgress({
    isActive,
    isComplete = false,
    statusText,
    className,
}: AnalysisProgressProps) {
    const [percent, setPercent] = useState(0);
    const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

    // isActive 가 true 로 바뀔 때마다 progress 를 0 에서 재시작
    useEffect(() => {
        if (!isActive || isComplete) {
            if (intervalRef.current) clearInterval(intervalRef.current);
            if (isComplete) setPercent(100);
            return;
        }

        setPercent(0);

        // 매 TICK_MS 마다 예상 진행률 계산
        const startTime = Date.now();
        intervalRef.current = setInterval(() => {
            const elapsed = Date.now() - startTime;
            // easeOut 곡선으로 자연스럽게 감속
            const linear = Math.min(elapsed / TOTAL_DURATION_MS, 1);
            const eased = 1 - (1 - linear) ** 2;
            const next = Math.min(eased * MAX_AUTO_PERCENT, MAX_AUTO_PERCENT);
            setPercent(Math.round(next));
        }, TICK_MS);

        return () => {
            if (intervalRef.current) clearInterval(intervalRef.current);
        };
    }, [isActive, isComplete]);

    if (!isActive && !isComplete) return null;

    // 표시할 라벨 결정
    const label = (() => {
        if (isComplete) return COMPLETE_LABEL;
        if (statusText) return statusText;
        if (percent >= MAX_AUTO_PERCENT) return DELAY_LABEL;
        // 현재 percent 에 맞는 단계 찾기 (역순 탐색)
        const stage = [...STAGES].reverse().find((s) => percent >= s.threshold);
        return stage?.label ?? STAGES[0].label;
    })();

    return (
        <div
            role="status"
            aria-label="발음 분석 진행 중"
            className={cn("flex w-full flex-col gap-2", className)}
        >
            {/* 단계 라벨 + 퍼센트 */}
            <div className="flex items-center justify-between text-xs font-medium">
                <span
                    className={cn(
                        "transition-colors duration-300",
                        isComplete
                            ? "text-[var(--color-success)]"
                            : "text-[var(--color-brown-400)]",
                    )}
                >
                    {label}
                </span>
                <span className="tabular-nums text-[var(--color-text-secondary)]">
                    {percent}%
                </span>
            </div>

            {/* Progress bar */}
            <div
                className="h-2 w-full overflow-hidden rounded-full bg-[rgba(122,85,53,0.12)]"
                aria-valuenow={percent}
                aria-valuemin={0}
                aria-valuemax={100}
            >
                <div
                    className={cn(
                        "h-full rounded-full transition-[width] duration-500 ease-out",
                        isComplete
                            ? "bg-[var(--color-success)]"
                            : "bg-[var(--color-brown-300)]",
                    )}
                    style={{ width: `${percent}%` }}
                />
            </div>

            {/* 단계 인디케이터 도트 */}
            <div className="flex items-center justify-between px-0.5">
                {STAGES.map((stage, i) => {
                    const active = percent >= stage.threshold;
                    return (
                        <div key={i} className="flex flex-col items-center gap-1">
                            <div
                                className={cn(
                                    "h-1.5 w-1.5 rounded-full transition-colors duration-300",
                                    active || isComplete
                                        ? isComplete
                                            ? "bg-[var(--color-success)]"
                                            : "bg-[var(--color-brown-400)]"
                                        : "bg-[rgba(122,85,53,0.25)]",
                                )}
                            />
                            <span
                                className={cn(
                                    "text-[10px] leading-none transition-colors duration-300",
                                    active || isComplete
                                        ? "text-[var(--color-brown-400)]"
                                        : "text-[var(--color-text-secondary)]",
                                )}
                            >
                                {stage.label.split(" ")[0]}
                            </span>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}

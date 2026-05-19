/**
 * P3.15 — placement test 도메인 타입.
 *
 * BE Kotlin DTO 와 1:1 동기화:
 *   ``BE/core-service/.../domain/user/dto/request/PlacementSubmitRequest.kt``
 *   ``BE/core-service/.../domain/user/dto/response/PlacementResultResponse.kt``
 */

import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";

export type PlacementDifficulty = "BEGINNER" | "INTERMEDIATE" | "ADVANCED";

/** 큐레이션된 placement 문장 한 건. */
export interface PlacementSentence {
    /** 안정적인 식별자 (BE 가 중복 검증에 사용). */
    id: string;
    /** 학습자가 읽을 한국어 문장. */
    text: string;
    /** 큐레이션된 난이도. UI 표시 + 진단 분석 보조. */
    difficulty: PlacementDifficulty;
    /** 어떤 L1 학습자에게 자극이 되는 문장인지. ``null`` 이면 모두 공통. */
    targetL1: "VI" | "ZH" | "JA" | null;
    /** 큐레이션 이유 (개발자/문서용, UI 노출 X). */
    rationale: string;
}

/**
 * BE 로 보낼 한 문장 분석 결과 (PlacementAttempt 와 동형).
 * 분석 응답의 ``wordResults`` 를 약식으로 매핑한다.
 */
export interface PlacementAttempt {
    sentenceId: string;
    sentenceText: string;
    wordResults: PlacementWordResult[];
}

export interface PlacementWordResult {
    isCorrect: boolean;
    phonemeResults?: PlacementPhonemeResult[] | null;
}

export interface PlacementPhonemeResult {
    isCorrect: boolean;
    l1Signature?: string | null;
}

/** 결과 응답. */
export interface PlacementResult {
    level: PlacementDifficulty;
    weakSignatures: PlacementWeakSignature[];
    recommendedStartCategory: string;
    completedAt: string;
}

/** 진단 상태 조회 응답 — 미완료 사용자는 placementCompleted=false. */
export interface PlacementStatus {
    placementCompleted: boolean;
    level?: PlacementDifficulty | null;
    weakSignatures?: PlacementWeakSignature[] | null;
    recommendedStartCategory?: string | null;
    completedAt?: string | null;
}

export interface PlacementWeakSignature {
    l1Signature: string;
    label: string;
    count: number;
}

/**
 * 한 문장 분석 응답을 BE 가 받는 PlacementWordResult 배열로 변환하는 헬퍼.
 * 발음 분석 파이프라인 응답의 ``PronunciationResultItem`` 중 BE 가 필요한 두 필드만 추린다.
 */
export function toPlacementWordResults(items: PronunciationResultItem[]): PlacementWordResult[] {
    return items.map((item) => ({
        isCorrect: Boolean(item.isCorrect),
        phonemeResults: item.phonemeResults?.map((ph) => ({
            isCorrect: Boolean(ph.isCorrect),
            l1Signature: ph.l1Signature ?? null,
        })) ?? null,
    }));
}

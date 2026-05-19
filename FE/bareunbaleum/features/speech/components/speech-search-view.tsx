"use client";

import { RecommendationPanel } from "@/features/recommendation/components/recommendation-panel";
import { useLearnerL1 } from "@/features/recommendation/utils/use-learner-l1";
import { SearchInput } from "@/features/speech/components/speech-search-input";

interface SpeechSearchViewProps {
    isSearching: boolean;
    searchError: string;
    onSearch: (text: string) => void;
}

export function SpeechSearchView({ isSearching, searchError, onSearch }: SpeechSearchViewProps) {
    const userL1 = useLearnerL1();

    return (
        <div className="flex flex-col items-center gap-8 py-8 sm:py-12">
            <div className="flex w-full flex-col items-center gap-6">
                <h1 className="text-center text-2xl font-bold text-[var(--color-text-primary)] text-balance">오늘은 어떤 발음을 공부해볼까요?</h1>
                <SearchInput onSubmit={onSearch} />
                {isSearching && <p className="text-sm text-[var(--color-text-secondary)]">교정 중...</p>}
                {searchError && <p className="text-sm font-medium text-[var(--color-error)]">{searchError}</p>}
            </div>

            {/*
             * 추천 문장 큐 — 검색 입력 아래에 표시. 클릭 시 ``onSearch``로
             * 텍스트가 흘러가 기존 검색-교정-분석 흐름을 그대로 탄다 (P1.6 drill의
             * `?q=` 라우팅과 동일한 진입점).
             *
             * 검색이 진행 중일 때는 패널을 숨겨 시각 노이즈를 줄인다.
             */}
            {!isSearching && (
                <RecommendationPanel
                    userL1={userL1}
                    onSelect={onSearch}
                    className="w-full max-w-xl"
                />
            )}
        </div>
    );
}

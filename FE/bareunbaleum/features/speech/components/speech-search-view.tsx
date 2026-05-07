"use client";

import { SearchInput } from "@/features/speech/components/speech-search-input";

interface SpeechSearchViewProps {
    isSearching: boolean;
    searchError: string;
    onSearch: (text: string) => void;
}

export function SpeechSearchView({ isSearching, searchError, onSearch }: SpeechSearchViewProps) {
    return (
        <div className="flex min-h-[60vh] flex-col items-center justify-center gap-8">
            <h1 className="text-center text-2xl font-bold text-[var(--color-text-primary)] text-balance">오늘은 어떤 발음을 공부해볼까요?</h1>
            <SearchInput onSubmit={onSearch} />
            {isSearching && <p className="text-sm text-[var(--color-text-secondary)]">교정 중...</p>}
            {searchError && <p className="text-sm font-medium text-[var(--color-error)]">{searchError}</p>}
        </div>
    );
}

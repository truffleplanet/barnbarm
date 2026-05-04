"use client";

import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Header } from "@/components/shared/header";
import { SearchInput } from "@/features/speech/components/search-input";
import { correctSpeechScript } from "@/features/speech/api/search-api";
import { Button } from "@/components/ui/button";
import type { SpeechScriptCorrectionResult } from "@/features/speech/types/script-correction";

type ViewState = "search" | "result";

export default function SearchPage() {
    const [view, setView] = useState<ViewState>("search");
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState("");
    const [result, setResult] = useState<SpeechScriptCorrectionResult | null>(null);

    const handleSearch = async (text: string) => {
        setIsSearching(true);
        setSearchError("");

        try {
            const response = await correctSpeechScript({
                inputText: text,
            });

            setResult(response.result);
            setView("result");
        } catch (error) {
            const normalizedError = error as { message?: string };
            setSearchError(normalizedError.message ?? "검색 중 오류가 발생했습니다.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleBack = () => {
        setView("search");
        setResult(null);
        setSearchError("");
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-4xl px-4 py-8">
                {view === "search" && (
                    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-8">
                        <h1 className="text-center text-2xl font-bold text-[var(--color-text-primary)] text-balance">문장을 입력해서 맞춤법을 교정해 보세요</h1>
                        <SearchInput onSubmit={handleSearch} placeholder="교정할 문장을 입력하세요" />
                        {isSearching && <p className="text-sm text-[var(--color-text-secondary)]">교정 중...</p>}
                        {searchError && <p className="text-sm font-medium text-[var(--color-error)]">{searchError}</p>}
                    </div>
                )}

                {view === "result" && result && (
                    <div className="space-y-6">
                        <div className="flex items-center gap-4">
                            <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                                <ArrowLeft className="h-5 w-5" />
                            </Button>
                            <span className="text-sm text-[var(--color-text-secondary)]">스크립트 맞춤법 교정 결과</span>
                        </div>

                        <div className="grid gap-6 md:grid-cols-2">
                            <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
                                <p className="mb-3 text-sm font-medium text-[var(--color-text-secondary)]">교정 전</p>
                                <p className="font-pretendard text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{result.original}</p>
                            </section>

                            <section className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-6">
                                <p className="mb-3 text-sm font-medium text-[var(--color-text-secondary)]">교정 후</p>
                                <p className="font-pretendard text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{result.processed}</p>
                            </section>
                        </div>
                    </div>
                )}
            </main>
        </div>
    );
}

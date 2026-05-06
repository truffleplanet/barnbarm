"use client";

import { cn } from "@/lib/utils";

interface HighlightedText {
  text: string;
  isError?: boolean;
}

interface AnalysisResultProps {
  title: string;
  originalText: string;
  userText?: string;
  highlightedParts?: HighlightedText[];
  corrections?: { original: string; corrected: string; explanation: string }[];
  className?: string;
}

export function AnalysisResult({ title, originalText, userText, highlightedParts, corrections, className }: AnalysisResultProps) {
  return (
    <div className={cn("overflow-hidden rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)]", className)}>
      <div className="border-b border-[var(--color-border)] bg-[var(--color-primary-100)] px-5 py-3">
        <h3 className="text-sm font-medium text-[var(--color-text-secondary)]">{title}</h3>
      </div>

      <div className="space-y-4 p-5">
        <div className="font-pretendard text-lg font-bold text-[var(--color-text-primary)]">{originalText}</div>

        {highlightedParts && (
          <div className="rounded-xl bg-[var(--color-primary-100)] p-4">
            <p className="mb-2 text-sm text-[var(--color-text-secondary)]">내 발음:</p>
            <p className="text-l font-pretendard font-bold">
              {highlightedParts.map((part, i) => (
                <span key={i} className={cn(part.isError ? "text-[var(--color-error)] underline decoration-wavy decoration-[var(--color-error)]" : "text-[var(--color-text-primary)]")}>
                  {part.text}
                </span>
              ))}
            </p>
          </div>
        )}

        {corrections && corrections.length > 0 && (
          <div className="space-y-3">
            {corrections.map((correction, i) => (
              <div key={i} className="rounded-xl border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 p-4 font-pretendard font-bold">
                <div className="mb-1 flex items-center gap-2">
                  <span className="text-[var(--color-error)] line-through">{correction.original}</span>
                  <span className="text-[var(--color-text-secondary)]">→</span>
                  <span className="font-medium text-[var(--color-success)]">{correction.corrected}</span>
                </div>
                <p className="text-sm text-[var(--color-text-secondary)]">{correction.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

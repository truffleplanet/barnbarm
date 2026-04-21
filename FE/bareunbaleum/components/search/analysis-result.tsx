"use client"

import { cn } from "@/lib/utils"

interface HighlightedText {
  text: string
  isError?: boolean
}

interface AnalysisResultProps {
  title: string
  originalText: string
  userText?: string
  highlightedParts?: HighlightedText[]
  corrections?: { original: string; corrected: string; explanation: string }[]
  className?: string
}

export function AnalysisResult({ 
  title, 
  originalText, 
  userText,
  highlightedParts,
  corrections,
  className 
}: AnalysisResultProps) {
  return (
    <div className={cn("rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] overflow-hidden", className)}>
      {/* Header */}
      <div className="px-5 py-3 bg-[var(--color-primary-100)] border-b border-[var(--color-border)]">
        <h3 className="text-sm font-medium text-[var(--color-text-secondary)]">{title}</h3>
      </div>
      
      {/* Content */}
      <div className="p-5 space-y-4">
        {/* Original text */}
        <div className="text-lg font-medium text-[var(--color-text-primary)]">
          {originalText}
        </div>
        
        {/* User's pronunciation with highlights */}
        {highlightedParts && (
          <div className="p-4 rounded-xl bg-[var(--color-primary-100)]">
            <p className="text-sm text-[var(--color-text-secondary)] mb-2">내 발음:</p>
            <p className="text-lg">
              {highlightedParts.map((part, i) => (
                <span 
                  key={i}
                  className={cn(
                    part.isError 
                      ? "text-[var(--color-error)] underline decoration-wavy decoration-[var(--color-error)]" 
                      : "text-[var(--color-text-primary)]"
                  )}
                >
                  {part.text}
                </span>
              ))}
            </p>
          </div>
        )}

        {/* Corrections list */}
        {corrections && corrections.length > 0 && (
          <div className="space-y-3">
            {corrections.map((correction, i) => (
              <div key={i} className="p-4 rounded-xl bg-[var(--color-warning)]/10 border-l-4 border-[var(--color-warning)]">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[var(--color-error)] line-through">{correction.original}</span>
                  <span className="text-[var(--color-text-secondary)]">→</span>
                  <span className="text-[var(--color-success)] font-medium">{correction.corrected}</span>
                </div>
                <p className="text-sm text-[var(--color-text-secondary)]">{correction.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

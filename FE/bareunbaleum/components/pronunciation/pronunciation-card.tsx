"use client"

import { cn } from "@/lib/utils"
import { SpeakerButton } from "./speaker-button"

interface PronunciationCardProps {
  word: string
  phonetic: string
  onPlayAudio?: () => void
  isActive?: boolean
  className?: string
}

export function PronunciationCard({ word, phonetic, onPlayAudio, isActive = false, className }: PronunciationCardProps) {
  return (
    <div 
      className={cn(
        "flex items-center justify-between rounded-2xl px-6 py-5 transition-all",
        isActive 
          ? "bg-[var(--color-primary-400)] text-[var(--color-brown-500)]" 
          : "bg-[var(--color-surface)] border border-[var(--color-border)]",
        className
      )}
    >
      <div className="flex flex-col gap-1">
        <span className={cn(
          "text-2xl font-bold",
          isActive ? "text-[var(--color-brown-500)]" : "text-[var(--color-text-primary)]"
        )}>
          {word}
        </span>
        <span className={cn(
          "text-base",
          isActive ? "text-[var(--color-brown-400)]" : "text-[var(--color-text-secondary)]"
        )}>
          [{phonetic}]
        </span>
      </div>
      {onPlayAudio && (
        <SpeakerButton onClick={onPlayAudio} />
      )}
    </div>
  )
}

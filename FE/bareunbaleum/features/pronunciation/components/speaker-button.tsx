"use client"

import { Volume2 } from "lucide-react"
import { cn } from "@/lib/utils"

interface SpeakerButtonProps {
  onClick: () => void
  isPlaying?: boolean
  className?: string
}

export function SpeakerButton({ onClick, isPlaying = false, className }: SpeakerButtonProps) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex items-center justify-center h-10 w-10 rounded-full transition-all duration-200",
        isPlaying 
          ? "bg-[var(--color-primary-400)] text-[var(--color-brown-500)]" 
          : "bg-[var(--color-brown-100)] hover:bg-[var(--color-brown-200)] text-[var(--color-brown-400)]",
        className
      )}
    >
      <Volume2 className="h-5 w-5" />
    </button>
  )
}

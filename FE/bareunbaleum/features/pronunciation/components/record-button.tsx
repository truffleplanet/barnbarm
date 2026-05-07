"use client"

import { Mic, Square } from "lucide-react"
import { cn } from "@/lib/utils"

type RecordingState = "idle" | "recording" | "review" | "complete"

interface RecordButtonProps {
  state: RecordingState
  onClick: () => void
  size?: "sm" | "md" | "lg"
  className?: string
  disabled?: boolean
}

export function RecordButton({ state, onClick, size = "md", className, disabled = false }: RecordButtonProps) {
  const sizeClasses = {
    sm: "h-12 w-12",
    md: "h-16 w-16",
    lg: "h-20 w-20"
  }

  const iconSizes = {
    sm: "h-5 w-5",
    md: "h-6 w-6",
    lg: "h-8 w-8"
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "relative flex items-center justify-center rounded-full transition-all duration-200",
        sizeClasses[size],
        state === "recording" 
          ? "bg-[var(--color-error)] text-white animate-pulse" 
          : "bg-[var(--color-brown-200)] hover:bg-[var(--color-brown-300)] text-[var(--color-brown-500)]",
        disabled && "cursor-not-allowed opacity-60 hover:bg-[var(--color-brown-200)]",
        className
      )}
    >
      {state === "recording" ? (
        <Square className={cn(iconSizes[size], "fill-current")} />
      ) : (
        <Mic className={iconSizes[size]} />
      )}
      
      {state === "recording" && (
        <span className="absolute -inset-1 rounded-full border-2 border-[var(--color-error)] animate-ping opacity-50" />
      )}
    </button>
  )
}

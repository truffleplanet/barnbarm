"use client"

import { cn } from "@/lib/utils"
import { Mascot } from "@/components/shared/mascot"

interface FeedbackMessageProps {
  type: "success" | "error" | "hint"
  message: string
  details?: string
  className?: string
}

export function FeedbackMessage({ type, message, details, className }: FeedbackMessageProps) {
  const mascotMood = type === "success" ? "happy" : type === "error" ? "sad" : "encouraging"
  
  return (
    <div className={cn(
      "flex flex-col items-center gap-4 p-6 rounded-2xl",
      type === "success" && "bg-[var(--color-success)]/10",
      type === "error" && "bg-[var(--color-error)]/10",
      type === "hint" && "bg-[var(--color-primary-200)]",
      className
    )}>
      <Mascot mood={mascotMood} size="md" />
      <p className={cn(
        "text-xl font-bold",
        type === "success" && "text-[var(--color-success)]",
        type === "error" && "text-[var(--color-error)]",
        type === "hint" && "text-[var(--color-brown-400)]"
      )}>
        {message}
      </p>
      {details && (
        <p className="text-sm text-[var(--color-text-secondary)] text-center max-w-md">
          {details}
        </p>
      )}
    </div>
  )
}


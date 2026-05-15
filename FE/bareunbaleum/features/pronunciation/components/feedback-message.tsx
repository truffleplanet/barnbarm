"use client"

import Image from "next/image"

import { cn } from "@/lib/utils"

interface FeedbackMessageProps {
  type: "success" | "error" | "hint"
  message: string
  details?: string
  className?: string
}

export function FeedbackMessage({ type, message, details, className }: FeedbackMessageProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-4 rounded-2xl p-6",
        type === "success" && "bg-[var(--color-success)]/10",
        type === "error" && "bg-[var(--color-error)]/10",
        type === "hint" && "bg-[var(--color-primary-200)]",
        className,
      )}
    >
      <Image src="/mascot/밤톨.png" alt="밤톨 마스코트" width={96} height={96} className="h-24 w-24" />
      <p
        className={cn(
          "text-xl font-bold",
          type === "success" && "text-[var(--color-success)]",
          type === "error" && "text-[var(--color-error)]",
          type === "hint" && "text-[var(--color-brown-400)]",
        )}
      >
        {message}
      </p>
      {details && <p className="max-w-md text-center text-sm text-[var(--color-text-secondary)]">{details}</p>}
    </div>
  )
}

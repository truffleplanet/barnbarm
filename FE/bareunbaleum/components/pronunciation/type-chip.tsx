"use client"

import { cn } from "@/lib/utils"

interface TypeChipProps {
  label: string
  isActive?: boolean
  onClick?: () => void
  className?: string
}

export function TypeChip({ label, isActive = false, onClick, className }: TypeChipProps) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "px-6 py-3 rounded-xl text-base font-medium transition-all duration-200",
        isActive
          ? "bg-[var(--color-primary-400)] text-[var(--color-brown-500)] shadow-md"
          : "bg-[var(--color-surface)] border-2 border-[var(--color-border)] text-[var(--color-text-primary)] hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-100)]",
        className
      )}
    >
      {label}
    </button>
  )
}

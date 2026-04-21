"use client"

import { cn } from "@/lib/utils"
import { ChevronRight } from "lucide-react"

interface SituationCardProps {
  title: string
  isSelected?: boolean
  onClick?: () => void
  className?: string
}

export function SituationCard({ title, isSelected = false, onClick, className }: SituationCardProps) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex items-center justify-between w-full px-5 py-4 rounded-xl text-left transition-all duration-200",
        isSelected
          ? "bg-[var(--color-primary-400)] text-[var(--color-brown-500)]"
          : "bg-[var(--color-surface)] border border-[var(--color-border)] text-[var(--color-text-primary)] hover:bg-[var(--color-primary-100)] hover:border-[var(--color-primary-300)]",
        className
      )}
    >
      <span className="font-medium">{title}</span>
      <ChevronRight className={cn(
        "h-5 w-5",
        isSelected ? "text-[var(--color-brown-400)]" : "text-[var(--color-text-secondary)]"
      )} />
    </button>
  )
}

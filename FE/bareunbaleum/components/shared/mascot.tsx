"use client"

import { cn } from "@/lib/utils"

type MascotMood = "happy" | "sad" | "neutral" | "encouraging"

interface MascotProps {
  mood?: MascotMood
  size?: "sm" | "md" | "lg"
  className?: string
}

export function Mascot({ mood = "neutral", size = "md", className }: MascotProps) {
  const sizeClasses = {
    sm: "w-16 h-16",
    md: "w-24 h-24",
    lg: "w-32 h-32"
  }

  return (
    <div className={cn("relative", sizeClasses[size], className)}>
      <svg viewBox="0 0 100 100" className="w-full h-full">
        {/* Chestnut body */}
        <ellipse cx="50" cy="55" rx="38" ry="35" fill="var(--color-brown-400)" />
        <ellipse cx="50" cy="52" rx="35" ry="32" fill="var(--color-brown-300)" />
        
        {/* Top cap/spike */}
        <path 
          d="M30 30 Q50 5 70 30 Q60 25 50 28 Q40 25 30 30" 
          fill="var(--color-brown-500)" 
        />
        <circle cx="50" cy="18" r="4" fill="var(--color-brown-400)" />
        
        {/* Face area - lighter */}
        <ellipse cx="50" cy="58" rx="28" ry="24" fill="var(--color-brown-100)" />
        
        {/* Eyes */}
        {mood === "happy" ? (
          <>
            <path d="M38 52 Q42 48 46 52" stroke="var(--color-brown-500)" strokeWidth="3" fill="none" strokeLinecap="round" />
            <path d="M54 52 Q58 48 62 52" stroke="var(--color-brown-500)" strokeWidth="3" fill="none" strokeLinecap="round" />
          </>
        ) : mood === "sad" ? (
          <>
            <ellipse cx="42" cy="50" rx="4" ry="5" fill="var(--color-brown-500)" />
            <ellipse cx="58" cy="50" rx="4" ry="5" fill="var(--color-brown-500)" />
            {/* Tear drops */}
            <ellipse cx="46" cy="58" rx="2" ry="3" fill="#87CEEB" opacity="0.8" />
            <ellipse cx="62" cy="56" rx="2" ry="3" fill="#87CEEB" opacity="0.8" />
          </>
        ) : (
          <>
            <ellipse cx="42" cy="50" rx="4" ry="5" fill="var(--color-brown-500)" />
            <ellipse cx="58" cy="50" rx="4" ry="5" fill="var(--color-brown-500)" />
            {/* Eye shine */}
            <circle cx="43" cy="48" r="1.5" fill="white" />
            <circle cx="59" cy="48" r="1.5" fill="white" />
          </>
        )}
        
        {/* Blush */}
        <ellipse cx="32" cy="60" rx="5" ry="3" fill="var(--color-primary-400)" opacity="0.4" />
        <ellipse cx="68" cy="60" rx="5" ry="3" fill="var(--color-primary-400)" opacity="0.4" />
        
        {/* Mouth */}
        {mood === "happy" ? (
          <path d="M42 68 Q50 78 58 68" stroke="var(--color-brown-500)" strokeWidth="2.5" fill="none" strokeLinecap="round" />
        ) : mood === "sad" ? (
          <path d="M42 72 Q50 64 58 72" stroke="var(--color-brown-500)" strokeWidth="2.5" fill="none" strokeLinecap="round" />
        ) : mood === "encouraging" ? (
          <>
            <ellipse cx="50" cy="70" rx="8" ry="6" fill="var(--color-brown-500)" />
            <ellipse cx="50" cy="68" rx="6" ry="3" fill="var(--color-error)" opacity="0.6" />
          </>
        ) : (
          <ellipse cx="50" cy="70" rx="5" ry="3" fill="var(--color-brown-500)" />
        )}
      </svg>
    </div>
  )
}

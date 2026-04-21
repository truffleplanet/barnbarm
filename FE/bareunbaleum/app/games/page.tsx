"use client"

import { Header } from "@/components/shared/header"
import { Mascot } from "@/components/shared/mascot"
import { Button } from "@/components/ui/button"
import { Gamepad2, Trophy, Star, Clock } from "lucide-react"

const games = [
  {
    id: "speed",
    title: "스피드 발음 챌린지",
    description: "제한 시간 안에 최대한 많은 단어를 정확하게 발음하세요!",
    icon: Clock,
    color: "var(--color-primary-400)",
    difficulty: "쉬움",
  },
  {
    id: "match",
    title: "발음 매칭 게임",
    description: "올바른 발음과 단어를 매칭해 보세요",
    icon: Star,
    color: "var(--color-success)",
    difficulty: "보통",
  },
  {
    id: "tournament",
    title: "발음 토너먼트",
    description: "다른 학습자들과 발음 실력을 겨뤄보세요",
    icon: Trophy,
    color: "var(--color-warning)",
    difficulty: "어려움",
  },
]

export default function GamesPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />
      
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div className="text-center mb-8">
          <h1 className="text-2xl font-bold text-[var(--color-text-primary)] mb-2">
            발음 게임
          </h1>
          <p className="text-[var(--color-text-secondary)]">
            재미있게 발음을 연습해 보세요!
          </p>
        </div>

        <div className="flex justify-center mb-8">
          <Mascot mood="happy" size="lg" />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {games.map((game) => (
            <div
              key={game.id}
              className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] overflow-hidden hover:shadow-lg transition-shadow"
            >
              <div 
                className="h-24 flex items-center justify-center"
                style={{ backgroundColor: game.color }}
              >
                <game.icon className="h-12 w-12 text-[var(--color-brown-500)]" />
              </div>
              <div className="p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-bold text-[var(--color-text-primary)]">{game.title}</h3>
                  <span className="px-2 py-1 text-xs rounded-full bg-[var(--color-primary-100)] text-[var(--color-text-secondary)]">
                    {game.difficulty}
                  </span>
                </div>
                <p className="text-sm text-[var(--color-text-secondary)]">{game.description}</p>
                <Button 
                  className="w-full gap-2 bg-[var(--color-primary-400)] hover:bg-[var(--color-primary-500)] text-[var(--color-brown-500)]"
                >
                  <Gamepad2 className="h-4 w-4" />
                  시작하기
                </Button>
              </div>
            </div>
          ))}
        </div>

        {/* Coming soon section */}
        <div className="mt-12 text-center p-8 rounded-2xl bg-[var(--color-primary-100)] border border-[var(--color-primary-300)]">
          <h3 className="text-lg font-bold text-[var(--color-text-primary)] mb-2">
            🎮 더 많은 게임이 준비 중이에요!
          </h3>
          <p className="text-[var(--color-text-secondary)]">
            새로운 발음 게임이 곧 추가됩니다. 기대해 주세요!
          </p>
        </div>
      </main>
    </div>
  )
}

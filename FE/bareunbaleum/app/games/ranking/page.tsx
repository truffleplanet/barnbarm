import Link from "next/link";
import { ChevronLeft, Trophy } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";

import { GAME_ROUTES } from "@/features/games/constants/game-menu";

export default function RankingPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
        <section className="rounded-3xl border border-[var(--color-border)] bg-[var(--color-surface)] p-8 text-center shadow-sm sm:p-10">
          <div className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-primary-200)] text-[var(--color-brown-500)]">
            <Trophy className="h-6 w-6" aria-hidden />
          </div>

          <h1 className="mt-4 text-2xl font-bold text-[var(--color-text-primary)] sm:text-3xl">
            게임 랭킹
          </h1>
          <p className="mt-4 text-[var(--color-text-secondary)]">
            랭킹 화면 상세 구성은 다음 단계에서 연동됩니다. 현재는 게임 선택 화면에서 이동 가능한 엔트리 라우트를 제공합니다.
          </p>

          <Button asChild variant="secondary" className="mt-8 border border-[var(--color-border)]">
            <Link href={GAME_ROUTES.hub}>
              <ChevronLeft className="h-4 w-4" aria-hidden />
              게임 목록으로 돌아가기
            </Link>
          </Button>
        </section>
      </main>
    </div>
  );
}

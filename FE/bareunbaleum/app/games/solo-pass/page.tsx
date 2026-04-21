import Link from "next/link";
import { ChevronLeft } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";

import { GAME_ROUTES } from "@/features/games/constants/game-menu";

export default function SoloPassPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
        <section className="rounded-3xl border border-[var(--color-border)] bg-[var(--color-surface)] p-8 text-center shadow-sm sm:p-10">
          <h1 className="text-2xl font-bold text-[var(--color-text-primary)] sm:text-3xl">
            혼자 발음 통과 게임
          </h1>
          <p className="mt-4 text-[var(--color-text-secondary)]">
            실제 게임 로직 연결 전 단계입니다. 선택 화면에서 진입할 수 있는 라우트와 기본 구조를 먼저 준비했습니다.
          </p>

          <Button asChild className="mt-8 bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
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

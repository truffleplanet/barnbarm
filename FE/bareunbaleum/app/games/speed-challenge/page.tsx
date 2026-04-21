import Link from "next/link";
import { ChevronLeft } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";

import { GAME_ROUTES } from "../_constants/game-menu";

export default function SpeedChallengePage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
        <section className="rounded-3xl border border-[var(--color-border)] bg-[var(--color-surface)] p-8 text-center shadow-sm sm:p-10">
          <h1 className="text-2xl font-bold text-[var(--color-text-primary)] sm:text-3xl">
            제한 시간 내에 빨리 말하기 게임
          </h1>
          <p className="mt-4 text-[var(--color-text-secondary)]">
            실제 게임 화면은 다음 단계에서 연결됩니다. 우선 새 게임 선택 화면과 라우팅 구조를 먼저 정리했습니다.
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

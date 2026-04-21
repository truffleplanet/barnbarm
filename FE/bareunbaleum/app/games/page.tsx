import Link from "next/link";
import { ChevronRight } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";

import { GameMenuCard } from "@/features/games/components/game-menu-card";
import { GAME_HUB_COPY, GAME_MENU_ITEMS, GAME_ROUTES } from "@/features/games/constants/game-menu";

const gameHubTitle = GAME_HUB_COPY.titleSuffix ? `${GAME_HUB_COPY.title} ${GAME_HUB_COPY.titleSuffix}` : GAME_HUB_COPY.title;

export default function GamesPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="relative isolate overflow-hidden">
        <div className="relative mx-auto w-full max-w-5xl px-4 pb-14 pt-12 sm:px-6 sm:pt-16 lg:px-8">
          <section className="text-center">
            <h1 className="text-3xl font-bold tracking-tight text-[var(--color-text-primary)] sm:text-4xl">{gameHubTitle}</h1>
            <p className="mx-auto mt-3 max-w-xl text-sm text-[var(--color-text-secondary)] sm:text-base">{GAME_HUB_COPY.description}</p>
          </section>

          <section aria-label="발음 게임 목록" className="mt-10">
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 md:gap-6">
              {GAME_MENU_ITEMS.map((game) => (
                <GameMenuCard key={game.id} game={game} />
              ))}
            </div>
          </section>

          <section className="mt-10 flex justify-center">
            <Button
              asChild
              variant="secondary"
              size="lg"
              className="h-12 rounded-xl border border-[var(--color-border)] px-6 text-base font-semibold text-[var(--color-brown-500)] shadow-sm hover:bg-[var(--color-primary-200)]"
            >
              <Link href={GAME_ROUTES.ranking}>
                랭킹 보러가기
                <ChevronRight className="h-4 w-4" aria-hidden />
              </Link>
            </Button>
          </section>
        </div>
      </main>
    </div>
  );
}

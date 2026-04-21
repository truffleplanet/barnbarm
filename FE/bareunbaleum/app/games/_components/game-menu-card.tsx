import Link from "next/link";
import { ArrowRight } from "lucide-react";

import type { GameMenuItem } from "../_constants/game-menu";

type GameMenuCardProps = {
  game: GameMenuItem;
};

export function GameMenuCard({ game }: GameMenuCardProps) {
  const Icon = game.icon;

  return (
    <article className="h-full">
      <Link
        href={game.href}
        className="group flex h-full min-h-64 flex-col justify-between rounded-3xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 shadow-sm transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-1 hover:border-[var(--color-primary-300)] hover:shadow-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--color-bg)] sm:p-8"
        aria-label={game.title}
      >
        <div className="space-y-4">
          <span className="inline-flex items-center gap-2 rounded-full bg-[var(--color-primary-100)] px-3 py-1 text-xs font-semibold text-[var(--color-brown-400)]">
            <Icon className="h-4 w-4" aria-hidden />
            {game.badge}
          </span>

          <h2 className="text-2xl font-bold leading-snug text-[var(--color-text-primary)]">
            {game.title}
          </h2>

          <p className="text-sm leading-relaxed text-[var(--color-text-secondary)]">
            {game.description}
          </p>
        </div>

        <span className="mt-8 inline-flex items-center gap-1 text-sm font-semibold text-[var(--color-primary-500)]">
          게임 시작하기
          <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" aria-hidden />
        </span>
      </Link>
    </article>
  );
}

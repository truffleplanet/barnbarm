import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

import type { RankedParticipant } from "../_constants/speed-challenge-data";
import { RankingBadge } from "./ranking-badge";

type ResultCardProps = {
  participant: RankedParticipant;
  large?: boolean;
  highlight?: boolean;
};

export function ResultCard({ participant, large = false, highlight = false }: ResultCardProps) {
  return (
    <Card
      className={cn(
        "relative items-center justify-between border-[var(--color-border)] bg-[var(--color-surface)] px-8 py-10 text-center shadow-sm",
        large ? "w-full max-w-xs sm:max-w-sm" : "min-h-56",
        highlight && "border-[var(--color-primary-400)] bg-[var(--color-primary-100)]",
      )}
    >
      <RankingBadge
        rank={participant.rank}
        size={large ? "lg" : "md"}
        className={cn("absolute -right-5 -top-5", !large && "-right-4 -top-4")}
      />

      <div className="mt-2 text-4xl font-bold text-[var(--color-text-primary)]">
        {participant.name}
      </div>

      <div className="text-3xl font-bold text-[var(--color-text-primary)]">
        {participant.score}점
      </div>
    </Card>
  );
}

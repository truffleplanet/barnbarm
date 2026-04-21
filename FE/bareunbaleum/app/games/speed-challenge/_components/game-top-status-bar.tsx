import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

import type { RankedParticipant, SpeedRound } from "../_constants/speed-challenge-data";
import { LiveRankingPanel } from "./live-ranking-panel";

type GameTopStatusBarProps = {
  round: number;
  totalRounds: number;
  currentRound: SpeedRound;
  remainingTime: number;
  timeProgress: number;
  topParticipants: ReadonlyArray<RankedParticipant>;
};

export function GameTopStatusBar({
  round,
  totalRounds,
  currentRound,
  remainingTime,
  timeProgress,
  topParticipants,
}: GameTopStatusBarProps) {
  return (
    <section
      aria-label="현재 라운드 정보"
      className="grid gap-4 lg:grid-cols-[minmax(120px,168px)_1fr_minmax(220px,260px)]"
    >
      <Card className="items-center justify-center border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-sm">
        <p className="text-sm font-medium text-[var(--color-text-secondary)]">현재 라운드</p>
        <p className="text-3xl font-bold text-[var(--color-text-primary)]">{round}라운드</p>
        <p className="text-xs text-[var(--color-text-secondary)]">총 {totalRounds}라운드</p>
      </Card>

      <Card className="gap-4 border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-sm sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-[var(--color-text-secondary)]">현재 제시어</p>
            <h1 className="mt-1 text-2xl font-bold text-[var(--color-text-primary)] sm:text-3xl">
              {currentRound.prompt}
            </h1>
          </div>
          <div className="rounded-lg bg-[var(--color-primary-100)] px-3 py-2 text-sm font-semibold text-[var(--color-brown-400)]">
            {remainingTime}초
          </div>
        </div>

        <Progress
          value={timeProgress}
          className="[&_[data-slot=progress-indicator]]:bg-[var(--color-primary-500)]"
          aria-label="남은 시간"
        />

        <p className="text-sm text-[var(--color-text-secondary)]">{currentRound.hint}</p>
      </Card>

      <LiveRankingPanel participants={topParticipants} />
    </section>
  );
}

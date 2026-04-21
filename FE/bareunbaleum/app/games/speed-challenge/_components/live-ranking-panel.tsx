import { Card } from "@/components/ui/card";

import type { RankedParticipant } from "../_constants/speed-challenge-data";

type LiveRankingPanelProps = {
  participants: ReadonlyArray<RankedParticipant>;
};

export function LiveRankingPanel({ participants }: LiveRankingPanelProps) {
  return (
    <Card className="gap-4 border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-sm">
      <h2 className="text-lg font-bold text-[var(--color-text-primary)]">실시간 랭킹</h2>
      <ol className="space-y-2">
        {participants.map((participant) => (
          <li
            key={participant.id}
            className="flex items-center justify-between rounded-lg bg-[var(--color-primary-100)] px-3 py-2 text-sm text-[var(--color-text-primary)]"
          >
            <span className="font-semibold">
              {participant.rank}등 · {participant.name}
            </span>
            <span className="font-bold">{participant.score}점</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

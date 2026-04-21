import type { RankedParticipant } from "../_constants/speed-challenge-data";
import { ResultCard } from "./result-card";

type ParticipantResultListProps = {
  participants: ReadonlyArray<RankedParticipant>;
};

export function ParticipantResultList({ participants }: ParticipantResultListProps) {
  const sortedParticipants = [...participants].sort((a, b) => a.rank - b.rank);

  return (
    <section aria-label="전체 순위 결과" className="mt-10">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {sortedParticipants.map((participant) => (
          <ResultCard
            key={participant.id}
            participant={participant}
            highlight={Boolean(participant.isMe)}
          />
        ))}
      </div>
    </section>
  );
}

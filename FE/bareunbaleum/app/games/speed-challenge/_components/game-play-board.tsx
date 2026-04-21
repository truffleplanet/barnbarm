import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

import type {
  RankedParticipant,
  SpeechGameStatus,
} from "../_constants/speed-challenge-data";

type GamePlayBoardProps = {
  participants: ReadonlyArray<RankedParticipant>;
  status: SpeechGameStatus;
};

type ParticipantState = {
  label: string;
  className: string;
};

function getParticipantState(
  isMe: boolean | undefined,
  status: SpeechGameStatus,
): ParticipantState {
  if (status === "completed") {
    return {
      label: "완료",
      className: "bg-[var(--color-success)] text-white",
    };
  }

  if (isMe) {
    if (status === "listening") {
      return {
        label: "발화 중",
        className: "bg-[var(--color-error)] text-white",
      };
    }

    if (status === "processing") {
      return {
        label: "판정 중",
        className: "bg-[var(--color-warning)] text-[var(--color-brown-500)]",
      };
    }

    return {
      label: "대기",
      className: "bg-[var(--color-primary-100)] text-[var(--color-brown-500)]",
    };
  }

  if (status === "processing") {
    return {
      label: "집계 중",
      className: "bg-[var(--color-primary-200)] text-[var(--color-brown-400)]",
    };
  }

  if (status === "listening") {
    return {
      label: "경쟁 중",
      className: "bg-[var(--color-brown-100)] text-[var(--color-brown-500)]",
    };
  }

  return {
    label: "준비",
    className: "bg-[var(--color-primary-100)] text-[var(--color-brown-500)]",
  };
}

export function GamePlayBoard({ participants, status }: GamePlayBoardProps) {
  return (
    <section aria-label="게임 진행 상황 보드">
      <Card className="gap-4 border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-sm sm:p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-[var(--color-text-primary)]">
            게임 진행 상황
          </h2>
          <p className="text-sm text-[var(--color-text-secondary)]">
            참가자 {participants.length}명
          </p>
        </div>

        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {participants.map((participant) => {
            const participantState = getParticipantState(participant.isMe, status);

            return (
              <li key={participant.id}>
                <article
                  className={cn(
                    "rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-3 shadow-sm transition-colors sm:p-4",
                    participant.isMe &&
                      "border-[var(--color-primary-400)] bg-[var(--color-surface)]",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-brown-200)] text-sm font-bold text-[var(--color-brown-500)]">
                      {participant.avatarLabel}
                    </div>
                    <span
                      className={cn(
                        "inline-flex rounded-full px-2 py-1 text-xs font-semibold",
                        participantState.className,
                      )}
                    >
                      {participantState.label}
                    </span>
                  </div>

                  <div className="mt-3">
                    <p className="text-lg font-bold text-[var(--color-text-primary)]">
                      {participant.name}
                    </p>
                    <p className="text-2xl font-bold text-[var(--color-text-primary)]">
                      {participant.score.toString().padStart(4, "0")}
                    </p>
                  </div>
                </article>
              </li>
            );
          })}
        </ul>
      </Card>
    </section>
  );
}

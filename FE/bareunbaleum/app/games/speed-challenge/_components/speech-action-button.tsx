import { Check, Loader2, Mic, Square } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { SpeechGameStatus } from "../_constants/speed-challenge-data";

type SpeechActionButtonProps = {
  status: SpeechGameStatus;
  onAction: () => void;
};

const statusCopy = {
  idle: {
    label: "말하기 시작",
    icon: Mic,
  },
  listening: {
    label: "녹음 종료",
    icon: Square,
  },
  processing: {
    label: "처리 중",
    icon: Loader2,
  },
  completed: {
    label: "완료",
    icon: Check,
  },
} as const;

export function SpeechActionButton({ status, onAction }: SpeechActionButtonProps) {
  const currentStatus = statusCopy[status];
  const Icon = currentStatus.icon;
  const isDisabled = status === "processing" || status === "completed";

  return (
    <Button
      type="button"
      onClick={onAction}
      disabled={isDisabled}
      aria-pressed={status === "listening"}
      aria-label={currentStatus.label}
      className={cn(
        "size-24 rounded-full border text-base font-bold shadow-md transition-all duration-200 focus-visible:ring-2 focus-visible:ring-[var(--color-primary-400)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--color-bg)] sm:size-28 sm:text-lg",
        status === "idle" &&
          "border-[var(--color-brown-200)] bg-[var(--color-brown-500)] text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)]",
        status === "listening" &&
          "border-[var(--color-error)] bg-[var(--color-error)] text-white hover:bg-[var(--color-error)]",
        status === "processing" &&
          "border-[var(--color-border)] bg-[var(--color-primary-100)] text-[var(--color-brown-400)]",
        status === "completed" &&
          "border-[var(--color-success)] bg-[var(--color-success)] text-white",
      )}
    >
      <span className="flex flex-col items-center gap-1">
        <Icon
          className={cn(
            "h-6 w-6",
            status === "processing" && "animate-spin",
            status === "listening" && "fill-current",
          )}
          aria-hidden
        />
        <span>{currentStatus.label}</span>
      </span>
    </Button>
  );
}

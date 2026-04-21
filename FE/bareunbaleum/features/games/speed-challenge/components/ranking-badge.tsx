import { cn } from "@/lib/utils";

type RankingBadgeProps = {
  rank: number;
  size?: "sm" | "md" | "lg";
  className?: string;
};

const sizeClassMap = {
  sm: "h-10 w-10 text-lg",
  md: "h-12 w-12 text-xl",
  lg: "h-16 w-16 text-2xl",
} as const;

export function RankingBadge({ rank, size = "md", className }: RankingBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center justify-center rounded-full bg-[var(--color-brown-200)] font-bold text-[var(--color-brown-500)] shadow-sm",
        sizeClassMap[size],
        className,
      )}
      aria-label={`${rank}등`}
    >
      {rank}등
    </span>
  );
}

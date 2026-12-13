import { cn } from "@/lib/cn";

export interface SkeletonProps {
  className?: string;
  /** En cas de prefers-reduced-motion, l'animation est désactivée par CSS. */
  shimmer?: boolean;
}

export function Skeleton({ className, shimmer = true }: SkeletonProps) {
  return (
    <div
      role="presentation"
      aria-hidden
      className={cn(
        "rounded-md border border-line/50 bg-line/60",
        shimmer && "animate-pulse motion-reduce:animate-none",
        className,
      )}
    />
  );
}

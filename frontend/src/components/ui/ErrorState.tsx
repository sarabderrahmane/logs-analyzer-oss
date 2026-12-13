"use client";

import { type ReactNode } from "react";

import { Button } from "./Button";
import { cn } from "@/lib/cn";

export interface ErrorStateProps {
  title?: ReactNode;
  description?: ReactNode;
  details?: string;
  retryLabel?: string;
  onRetry?: () => void;
  className?: string;
}

export function ErrorState({
  title = "Une erreur est survenue",
  description = "La requête n'a pas pu aboutir. Réessayez ou consultez les logs backend.",
  details,
  retryLabel = "Réessayer",
  onRetry,
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "rounded-xl border border-red-2/40 bg-red/5 p-5",
        "flex flex-col gap-3",
        className,
      )}
    >
      <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-red">
        Erreur
      </div>
      <h2 className="m-0 text-[16px] font-bold tracking-tight text-text">
        {title}
      </h2>
      <p className="m-0 text-[13px] text-text-2">{description}</p>
      {details && (
        <pre className="m-0 max-h-40 overflow-auto rounded-md border border-line bg-bg p-3 font-mono text-[11.5px] text-red whitespace-pre-wrap">
          {details}
        </pre>
      )}
      {onRetry && (
        <div>
          <Button variant="ghost" size="sm" onClick={onRetry}>
            {retryLabel}
          </Button>
        </div>
      )}
    </div>
  );
}

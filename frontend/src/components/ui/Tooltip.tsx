"use client";

import { type ReactNode } from "react";
import * as Radix from "@radix-ui/react-tooltip";

import { cn } from "@/lib/cn";

export interface TooltipProps {
  content: ReactNode;
  children: ReactNode;
  side?: "top" | "right" | "bottom" | "left";
  align?: "start" | "center" | "end";
  delayDuration?: number;
  className?: string;
}

/**
 * Tooltip a11y-ready basé sur Radix UI. À envelopper dans `TooltipProvider`
 * une fois en racine d'app si plusieurs tooltips coexistent (Radix accepte
 * aussi des Provider locaux par tooltip).
 */
export function Tooltip({
  content,
  children,
  side = "top",
  align = "center",
  delayDuration = 200,
  className,
}: TooltipProps) {
  return (
    <Radix.Provider delayDuration={delayDuration}>
      <Radix.Root>
        <Radix.Trigger asChild>{children}</Radix.Trigger>
        <Radix.Portal>
          <Radix.Content
            side={side}
            align={align}
            sideOffset={6}
            className={cn(
              "z-50 max-w-[280px] rounded-[7px] border border-line-2 bg-bg-2",
              "px-2.5 py-1.5 text-[11.5px] text-text-2 shadow-[0_8px_24px_rgba(16,24,40,0.12)]",
              "data-[state=delayed-open]:animate-in data-[state=closed]:animate-out",
              "data-[state=closed]:fade-out-0 data-[state=delayed-open]:fade-in-0",
              className,
            )}
          >
            {content}
            <Radix.Arrow className="fill-line-2" />
          </Radix.Content>
        </Radix.Portal>
      </Radix.Root>
    </Radix.Provider>
  );
}
